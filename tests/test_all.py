import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import analyze
import collect
import kappa
import make_sample
import review

PATTERNS = json.loads((ROOT / "src" / "patterns.json").read_text(encoding="utf-8"))


def rows(*items):
    return analyze.localize([{"source": "x", "session": s, "at": at, "text": t, "prev": ""} for s, at, t in items], make_sample.ZONE)


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def put(self, path, events):
        path = self.home / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(make_sample.jsonl(events), encoding="utf-8")
        return path

    def texts(self, exports=(), jsonls=()):
        return [r["text"] for r in collect.collect(self.home, exports, jsonls)[0]]


class Redact(unittest.TestCase):
    def test_secrets_and_contacts(self):
        # 伏せ字のテスト用に作った架空の値。本物の鍵やパスワードではない（検査ツールが反応することがある）
        text = collect.redact('API_KEY=abcd1234 "token": "zzzz9999" パスワードは hunter22 a.b@example.com 03-1234-5678 09012345678 +81 90-1234-5678 4111 1111 1111 1111 /Users/taro/x C:\\Users\\hanako\\y ghp_' + "a1" * 12)
        for secret in ("abcd1234", "zzzz9999", "hunter22", "example.com", "1234-5678", "09012345678", "4111", "taro", "hanako", "a1a1"):
            self.assertNotIn(secret, text)
        text = collect.redact('hooks https://hooks.slack.com/services/T0/B0/abcd glpat-abcdefghijklmn hf_abcdefghijklmn Bearer abc123 pwd=qwer1 password is hunter2 パスワード hunter3 curl -u me:pw99 x 0312345678 ０３－１２３４－５６７８ password: "a b c1"')
        for secret in ("abcd", "abc123", "qwer1", "hunter", "pw99", "0312345678", "１２３４", "b c1"):
            self.assertNotIn(secret, text)
        self.assertNotIn("abcd1234", collect.redact("APIキーは abcd1234 です"))
        self.assertEqual(collect.redact("キーワードは会議です。鍵は玄関に"), "キーワードは会議です。鍵は玄関に")

    def test_a_secret_on_the_cut_is_hidden(self):
        key = "sk-" + "a1" * 20  # 架空の値
        for tail in range(collect.PREVIOUS - 45, collect.PREVIOUS + 5, 5):
            found = collect.row("x", "s", "2026-05-01T00:00:00Z", "はい", f"鍵は {key} です" + "。" * tail)
            self.assertNotIn("a1a1", found["prev"])
        long = collect.row("x", "s", "2026-05-01T00:00:00Z", "あ" * (collect.LONGEST - 10) + f" {key} ")
        self.assertNotIn("a1", long["text"])

    def test_pin_and_url_token(self):
        text = collect.redact("暗証番号 4821 PINは 7391 https://example.com/a?token=q1w2e3r4&x=1 npm_abcdefghijkl12")  # 架空の値
        for secret in ("4821", "7391", "q1w2", "npm_a"):
            self.assertNotIn(secret, text)

    def test_long_input_is_fast(self):
        self.assertTrue(collect.redact("a" * 200_000 + " " + "1 " * 50_000))


class ClaudeCode(Base):
    def user(self, text, **more):
        return {"type": "user", "timestamp": "2026-12-01T00:00:00Z", "sessionId": "s", "uuid": text if isinstance(text, str) else "u", "message": {"content": text}} | more

    def test_only_typed_messages(self):
        self.put(".claude/projects/p/s.jsonl", [
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "できました"}]}},
            self.user("続けてください"), self.user("続けてください"),
            self.user([{"type": "tool_result", "content": "x"}]),
            self.user("<system-reminder>x</system-reminder>"), self.user("<command-name>/clear</command-name>"),
            self.user("下請けへの指示", isSidechain=True), self.user("要約", isCompactSummary=True), self.user("自動実行", promptSource="sdk")])
        self.put(".claude/projects/p/s/subagents/a.jsonl", [self.user("下請けの中")])
        found, _ = collect.collect(self.home, [], [])
        self.assertEqual([(r["text"], r["prev"]) for r in found], [("続けてください", "できました")])

    def test_records_without_ids_are_all_counted(self):
        events = [self.user(f"依頼{i}") for i in range(50)]
        for event in events:
            del event["uuid"]
        self.put(".claude/projects/p/s.jsonl", events)
        self.assertEqual(len(self.texts()), 50)

    def test_editor_context_is_removed(self):
        self.put(".claude/projects/p/s.jsonl", [self.user("<ide_opened_file>a.py</ide_opened_file>\nはい"), {"type": "user", "timestamp": 5, "message": None}, self.user("時刻が変", timestamp="garbage")])
        self.put(".codex/sessions/2026/12/01/rollout-a.jsonl", [{"timestamp": "2026-12-02T00:00:00Z", "type": "event_msg", "payload": {"type": "user_message", "message": "# Context from my IDE setup:\n## Open tabs:\n- a\n## My request for Codex:\n続けて"}}])
        self.assertEqual(self.texts(), ["はい", "続けて"])

    def test_messages_sent_while_working(self):
        self.put(".claude/projects/p/s.jsonl", [self.user("最初の依頼")])
        self.put(".claude/history.jsonl", [{"display": t, "timestamp": str(1796083260000), "sessionId": "s"} for t in ("最初の依頼", "作業中に足した依頼", "[Pasted text #1 +20 lines]")])
        self.assertEqual(self.texts(), ["最初の依頼", "作業中に足した依頼"])

    def test_copies_repeats_and_broken_records(self):
        self.put(".claude/projects/p/a-copy.jsonl", [self.user("最初の依頼", uuid="1", sessionId="copy")])
        self.put(".claude/projects/p/b.jsonl", [self.user([{"type": "text", "text": 5}]), self.user("最初の依頼", uuid="1"), self.user("続けて", uuid="2")])
        (self.home / ".claude/projects/p/broken.jsonl").symlink_to(self.home / "nowhere")
        near = 1796083200000 + 60_000
        self.put(".claude/history.jsonl", [{"display": t, "timestamp": near, "sessionId": s} for t, s in (("最初の依頼", "s"), ("続けて", "s"), ("続けて", "s"), ("最初の依頼", None))])
        with (self.home / ".claude/history.jsonl").open("a", encoding="utf-8") as file:
            file.write('{"display": "絵文字\\ud83d", "timestamp": 1777593600000, "sessionId": "old"}\n')
        found = self.texts()
        self.assertEqual(sorted(found), sorted(["最初の依頼", "続けて", "続けて", "絵文字?"]))

    def test_history_fills_deleted_sessions(self):
        self.put(".claude/projects/p/s.jsonl", [self.user("新しい会話の文")])
        self.put(".claude/history.jsonl", [
            {"display": "春に頼んだこと", "timestamp": 1777593600000, "project": "/w", "sessionId": "old"},
            {"display": "会話の番号がない頃の文", "timestamp": 1767225600000, "project": "/w"},
            {"display": "/clear", "timestamp": 1777593600000, "sessionId": "old"}, {"display": "!ls", "timestamp": 1777593600000, "sessionId": "old"},
            {"display": "新しい会話の文", "timestamp": 1796083200000, "sessionId": "s"}])
        self.assertEqual(self.texts(), ["会話の番号がない頃の文", "春に頼んだこと", "新しい会話の文"])


class Codex(Base):
    def test_typed_once_and_no_automation(self):
        at = "2026-12-01T00:00:00Z"
        def session(name, source, text):
            say = {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}
            self.put(f".codex/sessions/2026/12/01/rollout-{name}.jsonl", [
                {"timestamp": at, "type": "session_meta", "payload": {"id": name, "source": source}},
                {"timestamp": at, "type": "response_item", "payload": {**say, "content": [{"type": "input_text", "text": "# AGENTS.md instructions"}]}},
                {"timestamp": at, "type": "response_item", "payload": say},
                {"timestamp": at, "type": "event_msg", "payload": {"type": "user_message", "message": text}}])
        session("a", "cli", "表を直して")
        session("b", "exec", "自動")
        session("c", {"subagent": "review"}, "下請け")
        self.put(".codex/history.jsonl", [{"session_id": "a", "ts": 1796083200, "text": "表を直して"}, {"session_id": "z", "ts": 1767225600, "text": "古い依頼"}])
        self.assertEqual(self.texts(), ["古い依頼", "表を直して"])


class Exports(Base):
    def test_chatgpt_follows_visible_branch(self):
        def node(parent, role, text, **meta):
            return {"parent": parent, "message": {"author": {"role": role}, "create_time": 1767225600.5, "content": {"content_type": "text", "parts": [text]}, "metadata": meta}}
        talk = {"id": "c", "current_node": "d", "mapping": {"a": {"parent": None, "message": None}, "b": node("a", "user", "書き直す前"), "c": node("a", "user", "書き直した後"),
                "h": node("c", "user", "隠れた文", is_visually_hidden_from_conversation=True), "d": node("h", "assistant", "はい")}}
        path = self.home / "conversations.json"
        path.write_text(json.dumps([talk]), encoding="utf-8")
        self.assertEqual(self.texts([path]), ["書き直した後"])
        self.assertEqual(self.texts([path, path]), ["書き直した後"])

    def test_generic_jsonl(self):
        path = self.put("g.jsonl", [{"at": "2026-05-01T09:00:00", "text": "並べ替えて"}, {"at": "2026/05/02 09:00", "text": "足して"}, {"text": "時刻なし"}, {"at": "garbage", "text": "x"}])
        self.assertEqual(self.texts(jsonls=[path]), ["並べ替えて", "足して"])

    def test_broken_files_do_not_stop_the_rest(self):
        good = {"uuid": "g", "chat_messages": [{"sender": "human", "text": "残る文", "created_at": "2026-05-01T00:00:00Z"}, {"sender": "human", "text": "時刻なし", "created_at": None}]}
        files = {"bad.json": b"{bad", "cut.zip": b"PK\x03\x04xx", "none.json": b"[]", "bom.json": b"\xef\xbb\xbf" + json.dumps([None, {"mapping": 3}, good]).encode()}
        for name, data in files.items():
            (self.home / name).write_bytes(data)
        found, notes = collect.collect(self.home, [self.home / n for n in files] + [self.home / "missing.zip"], [])
        self.assertEqual([r["text"] for r in found], ["残る文"])
        self.assertEqual(sum("読めなかった" in n for n in notes), 3)
        self.assertTrue(any("見つからない（" in n and "missing" in n for n in notes))


class Analyze(unittest.TestCase):
    def test_reuse_needs_two_talks_within_a_day(self):
        text = "来月の定休日のお知らせをこのページにも載せてください"
        near = rows(("a", "2026-01-05T00:00:00Z", text), ("b", "2026-01-05T01:00:00Z", text))
        far = rows(("a", "2026-01-05T00:00:00Z", text), ("b", "2026-01-07T01:00:00Z", text))
        self.assertEqual(analyze.label(near, PATTERNS), ["fanout"] * 2)
        self.assertEqual(analyze.label(far, PATTERNS), ["clear"] * 2)

    def test_ordinary_sentences_are_not_patterns(self):
        for text in ("AとBはどう違いますか", "必ずしも要りません", "これからはじめる作業の案をください", "Why does it always fail"):
            self.assertEqual(analyze.classify(text, False, PATTERNS), "clear", text)
        self.assertEqual(analyze.classify("文章を見直してください", False, PATTERNS), "check")

    def test_go_on(self):
        for text in ("続けて", "続けて下さい", "OK、続けてください", "continue"):
            self.assertTrue(analyze.GO_ON.fullmatch(text), text)
            self.assertEqual(analyze.classify(text, False, PATTERNS), "push", text)
        for text in ("続けて3件を直してください", "はい", "進めて"):
            self.assertFalse(analyze.GO_ON.fullmatch(text), text)
        for text in ("はい、お願いします", "よろしくお願いします", "了解です。進めてください"):
            self.assertEqual(analyze.classify(text, False, PATTERNS), "push", text)

    def test_streak(self):
        days = [r["time"].date() for r in rows(*[(str(i), f"2026-02-{d}T03:00:00Z", "x") for i, d in enumerate(("26", "27", "28"))], ("m", "2026-03-01T03:00:00Z", "x"), ("n", "2026-03-05T03:00:00Z", "x"))]
        self.assertEqual(analyze.streak(set(days)), 4)


class EndToEnd(Base):
    def run_review(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = review.run([*argv, "--utc-offset", "9", "--out", str(self.home / "out")])
        return code, said.getvalue()

    def test_every_sample_message_is_counted_once(self):
        self.assertEqual(self.run_review("--demo")[0], 0)
        summary = json.loads((self.home / "out" / "summary.json").read_text(encoding="utf-8"))
        written = sum(len(texts) for *_, texts in make_sample.talks(2026))
        self.assertEqual(summary["messages"], written)
        self.assertEqual(sum(sum(w[1:]) for w in summary["weeks"]), written)
        self.assertEqual(sum(map(sum, summary["heat"])), written)
        self.assertEqual(sum(sum(m[1:]) for m in summary["months"]), written)

    def test_shareable_files_hold_no_text(self):
        self.run_review("--demo")
        out = self.home / "out"
        shared = (out / "river.html").read_text(encoding="utf-8") + (out / "summary.json").read_text(encoding="utf-8")
        for line in (out / "instructions.jsonl").read_text(encoding="utf-8").splitlines():
            text = json.loads(line)["text"]
            if len(text) > 6:
                self.assertNotIn(text, shared)
        self.assertNotIn("/work/demo", shared)
        if os.name == "posix":
            self.assertEqual((out / "instructions.jsonl").stat().st_mode & 0o777, 0o600)

    def test_year_to_look_back_on(self):
        for today, wanted in ((date(2026, 12, 24), 2026), (date(2027, 1, 3), 2026), (date(2027, 5, 1), 2027), (date(2030, 5, 1), 2026)):
            self.assertEqual(review.pick_year({2026: 9, 2027: 1}, today), wanted)

    def test_names_the_other_years(self):
        path = self.put("y.jsonl", [{"at": f"2026-05-0{d}T09:00:00Z", "text": "依頼"} for d in (1, 2, 3)] + [{"at": "2027-01-02T09:00:00Z", "text": "依頼"}])
        code, said = self.run_review("--no-local", "--jsonl", str(path), "--year", "2026")
        self.assertEqual(code, 0)
        self.assertIn("2026年: 3件", said)
        self.assertIn("2027年 1件", said)
        self.assertIn("2026年 3件", self.run_review("--no-local", "--jsonl", str(path), "--year", "2019")[1])

    def test_sample_does_not_mix_with_own_records(self):
        self.assertEqual(review.parse(["--demo"]).out, None)
        here = os.getcwd()
        os.chdir(self.home)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                review.run(["--demo"])
        finally:
            os.chdir(here)
        self.assertTrue((self.home / "out-demo" / "river.html").exists())
        self.assertFalse((self.home / "out").exists())

    def test_wrong_options_are_explained(self):
        for argv in (["--utc-offset", "30"], ["--mark", "2026/09/14=x"], ["--mark", "2026-09-14"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                review.parse(argv)

    def test_nothing_found(self):
        code, said = self.run_review("--home", str(self.home))
        self.assertEqual(code, 1)
        self.assertIn("docs/collect.md", said)


class Kappa(unittest.TestCase):
    def test_known_value(self):
        self.assertEqual(kappa.kappa(list("aabb"), list("aabb")), (1.0, 1.0))
        self.assertAlmostEqual(kappa.kappa(list("aabb"), list("abab"))[1], 0.0)


if __name__ == "__main__":
    unittest.main()
