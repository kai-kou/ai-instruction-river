"""架空の記録を、本物と同じ置き場所と形式で作る。実在の記録は使っていない。

会話記録は最後の30日だけ残し、それより前は入力履歴だけにする。
Claude Codeの初期設定で起きることを、そのまま再現するため。
"""
import json
import random
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

NOUN = ["検索画面", "請求書の一覧", "予約フォーム", "週報", "在庫の表", "ログイン画面", "案内メール", "売上のグラフ", "会議メモ", "料金ページ"]
ASK = ["{}に並べ替えを付けてください", "{}をCSVで出せるようにしてください", "{}の弱い所を教えてください", "{}の文章を短くしてください", "{}が遅い理由を調べてください", "{}の設計案を3つ出してください", "{}を英語にしてください"]
REPEAT = {
    "push": ["続けてください", "はい", "進めてください"],
    "redo": ["{}の日付が違います。直してください", "{}の表示が動きません。修正してください"],
    "remind": ["{}では、今後は金額を必ず税込みで書いてください", "{}を変える前に、毎回バックアップを取ってください"],
    "check": ["{}の合計が合っているか確認してください", "{}のテストをしてから渡してください"],
}
ZONE = timezone(timedelta(hours=9))


def talks(year: int, seed: int = 7):
    """(日時, 道具, 会話, 文の並び)。秋から、念押しと直しが減る筋書き。"""
    rng, day = random.Random(seed), datetime(year, 1, 5, tzinfo=ZONE)
    while day < datetime(year, 12, 24, tzinfo=ZONE):
        progress = (day.month - 1 + day.day / 31) / 12
        busy = 0.35 if day.weekday() >= 5 else 0.55 + 0.4 * progress
        for _ in range(rng.choice([1, 1, 2, 2, 3, 4]) + int(progress * 3) if rng.random() < busy else 0):
            tool = rng.choices(["ChatGPT", "Claude", "Claude Code", "Codex"], [6 - 5 * progress, 1.2, 0.4 + 5 * progress, 1.6 * progress])[0]
            at = day + timedelta(hours=rng.choices(range(24), [2, 1, 0, 0, 0, 0, 1, 2, 4, 8, 9, 7, 4, 6, 8, 8, 7, 6, 4, 4, 6, 9, 8, 5])[0], minutes=rng.randrange(60))
            texts, share = [], 0.42 if progress < 0.7 else 0.17
            for _ in range(rng.choice([1, 2, 2, 3, 4, 6])):
                pool = REPEAT[rng.choices(list(REPEAT), [3, 3, 2, 2])[0]] if texts and rng.random() < share else ASK
                noun = rng.choice(NOUN) + ("" if rng.random() < 0.08 else f"（{rng.randint(1, 900)}番）")
                texts.append(rng.choice(pool).format(noun))
            yield at, tool, str(uuid.UUID(int=rng.getrandbits(128))), texts
        if day.day == 14:
            text = f"{day.month}月の定休日のお知らせを、このページにも載せてください"
            for copy in range(rng.randint(3, 7)):
                yield day + timedelta(hours=11, minutes=copy * 5), "Claude Code", str(uuid.UUID(int=rng.getrandbits(128))), [text]
        day += timedelta(days=1)


def write(home: Path, year: int = 2026) -> list[Path]:
    """home に記録を書き、書き出しファイルの場所を返す。"""
    claude, codex = home / ".claude", home / ".codex"
    (claude / "projects" / "-work-demo").mkdir(parents=True)
    codex.mkdir(parents=True)
    kept = datetime(year, 12, 24, tzinfo=ZONE) - timedelta(days=30)
    typed, gpt, chats, codex_typed = [], [], [], []
    for at, tool, session, texts in talks(year):
        turns = [(at + timedelta(minutes=4 * i), t) for i, t in enumerate(texts)]
        if tool == "Claude Code":
            typed += [{"display": t, "pastedContents": {}, "timestamp": int(a.timestamp() * 1000), "project": "/work/demo", "sessionId": session} for a, t in turns]
            if at >= kept:
                lines = []
                for i, (a, t) in enumerate(turns):
                    lines += [{"type": "user", "uuid": f"{session}-{i}", "sessionId": session, "timestamp": utc(a), "message": {"role": "user", "content": t}},
                              {"type": "assistant", "sessionId": session, "timestamp": utc(a), "message": {"role": "assistant", "content": [{"type": "text", "text": "できました。"}]}}]
                (claude / "projects" / "-work-demo" / f"{session}.jsonl").write_text(jsonl(lines), encoding="utf-8")
        elif tool == "Codex":
            codex_typed += [{"session_id": session, "ts": int(a.timestamp()), "text": t} for a, t in turns]
            folder = codex / "sessions" / f"{at:%Y/%m/%d}"
            folder.mkdir(parents=True, exist_ok=True)
            lines = [{"timestamp": utc(at), "type": "session_meta", "payload": {"id": session, "cwd": "/work/demo", "source": "cli"}},
                     {"timestamp": utc(at), "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>x</environment_context>"}]}}]
            lines += [{"timestamp": utc(a), "type": "event_msg", "payload": {"type": "user_message", "message": t, "images": []}} for a, t in turns]
            (folder / f"rollout-{at:%Y-%m-%dT%H-%M-%S}-{session}.jsonl").write_text(jsonl(lines), encoding="utf-8")
        elif tool == "ChatGPT":
            mapping, parent = {"root": {"id": "root", "parent": None, "message": None}}, "root"
            for i, (a, t) in enumerate(turns):
                for role, text in (("user", t), ("assistant", "できました。")):
                    node = f"{i}-{role}"
                    mapping[node] = {"id": node, "parent": parent, "message": {"author": {"role": role}, "create_time": a.timestamp(), "content": {"content_type": "text", "parts": [text]}, "metadata": {}}}
                    parent = node
            gpt.append({"conversation_id": session, "create_time": at.timestamp(), "mapping": mapping, "current_node": parent})
        else:
            chats.append({"uuid": session, "created_at": utc(at), "chat_messages": [m for a, t in turns for m in (
                {"sender": "human", "created_at": utc(a), "text": t, "content": [{"type": "text", "text": t}]},
                {"sender": "assistant", "created_at": utc(a), "text": "できました。", "content": []})]})
    (claude / "history.jsonl").write_text(jsonl(typed), encoding="utf-8")
    (codex / "history.jsonl").write_text(jsonl(codex_typed), encoding="utf-8")
    exports = [home / "chatgpt-export.zip", home / "claude-export.zip"]
    with zipfile.ZipFile(exports[0], "w") as z:
        half = len(gpt) // 2
        z.writestr("conversations-000.json", json.dumps(gpt[:half], ensure_ascii=False))
        z.writestr("conversations-001.json", json.dumps(gpt[half:], ensure_ascii=False))
    with zipfile.ZipFile(exports[1], "w") as z:
        z.writestr("conversations.json", json.dumps(chats, ensure_ascii=False))
    return exports


def utc(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def jsonl(rows) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


if __name__ == "__main__":
    import sys
    target = Path(sys.argv[1])
    print(f"架空の記録を書いた: {target}", *write(target), sep="\n  ")
