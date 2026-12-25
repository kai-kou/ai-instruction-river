"""手元の記録から、人が打った指示だけを伏せ字つきで集める。

読むもの: Claude Code（会話記録と入力履歴）、Codex CLI（会話記録と入力履歴）、
ChatGPTの書き出し、Claudeの書き出し、at と text を持つJSONL。
どの読み取りも {source, session, at, text, prev} を返す。形式は docs/collect.md。
"""
import json
import os
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

SECRET = re.compile(
    r"https://(?:hooks\.slack\.com|(?:\w+\.)?discord(?:app)?\.com/api/webhooks)/\S+|(?<=://)[^\s/:@]+:[^\s/@]+(?=@)"
    r"|xox[a-z]-[\w-]+|xapp-[\w-]+|ya29\.[\w-]+|[sr]k[-_][\w-]{10,}|gh[pousr]_\w{10,}|github_pat_\w+|glpat-[\w-]{10,}|hf_\w{10,}|npm_\w{10,}|SG\.[\w.-]{16,}|AIza[\w-]{20,}|AKIA\w{12,}"
    r"|eyJ[\w-]{10,}\.[\w.-]+|-----BEGIN [A-Z ]+-----[\s\S]*?-----END [A-Z ]+-----"
    r"|(?<![\w/.-])(?=[\w+/=-]{0,200}\d)(?=[\w+/=-]{0,200}[a-zA-Z])[\w+/=-]{32,}(?!\w)"
)
VALUE = r"(?:\"[^\"\n]+\"|'[^'\n]+'|\S{4,})"
KEY_VALUE = re.compile(
    r"((?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|PWD|PASS|COOKIE|パスワード|暗証番号)\w{0,40}[\"']?\s{0,5}(?:[=:：]|は|\bis\b)\s{0,5}|\bBearer\s+|\s-u\s+(?=\S+:))" + VALUE, re.IGNORECASE)
LOOSE_PASSWORD = re.compile(r"((?:password|パスワード|暗証番号|トークン|キー|鍵|(?<![a-z])pin(?![a-z]))\s*(?:[:：=]|は)?\s*)(?=[!-~]*\d)[!-~]{4,}", re.IGNORECASE)
MAIL = re.compile(r"[\w.+-]{1,64}@[\w-]+\.[\w.]+")
DASH = r"[ \-－−‐ー()（）]"
PHONE = re.compile(rf"(?<!\d)(?:[+＋]81{DASH}?|[0０])\d{{1,3}}{DASH}{{1,2}}\d{{2,4}}{DASH}{{1,2}}\d{{3,4}}(?!\d)|(?<!\d)[0０]\d{{9,10}}(?!\d)")
LONG_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
HOME_PATH = re.compile(r"(/(?:Users|home)/|[A-Za-z]:\\Users\\)[^/\\\s\"']+")
# 道具が人の発言の形で差し込む文。人の指示として数えない
AUTOMATIC = re.compile(
    r"^\s*(<(task-notification|local-command|command-|system-reminder|bash-|environment_context|user_instructions|INSTRUCTIONS|permissions|turn_aborted|skill)"
    r"|# AGENTS\.md|This session is being continued|Stop hook|Caveat:|\[Request interrupted)"
)
COMMAND = re.compile(r"^\s*(/[a-zA-Z][\w:-]*(\s|$)|!)")
# エディタの拡張が、人の文の前後に足す情報
EDITOR = re.compile(r"<(ide_\w+|system-reminder)>[\s\S]*?</\1>")
CODEX_EDITOR = re.compile(r"^\s*# Context from my IDE setup:[\s\S]*?## My request for Codex:\s*")
ATTACHED = re.compile(r"\[(Pasted text|Image|\.\.\.Truncated)")  # 会話記録では中身に置き換わる
PREVIOUS = 500
LONGEST = 20_000
READABLE = 200_000  # これより長い文は、伏せ字の前に切る（時間がかかりすぎるため）
BROKEN = (AttributeError, KeyError, TypeError, ValueError, OSError, RecursionError, zipfile.BadZipFile)


def redact(text: str) -> str:
    text = LOOSE_PASSWORD.sub(r"\1[伏字]", KEY_VALUE.sub(r"\1[伏字]", text))
    for pattern, label in ((SECRET, "[伏字]"), (MAIL, "[メール]"), (PHONE, "[電話]"), (LONG_NUMBER, "[番号]"), (HOME_PATH, r"\1[利用者]")):
        text = pattern.sub(label, text)
    return text


def row(source, session, at, text, prev=""):
    """人の文でないもの、時刻が読めないものはNone。"""
    if not isinstance(text, str):
        return None
    text = whole(text)
    text = CODEX_EDITOR.sub("", EDITOR.sub("", text)).strip()
    at = stamp(at)
    if not text or not at or AUTOMATIC.match(text):
        return None
    prev = whole(prev) if isinstance(prev, str) else ""
    # 先に伏せ字にしてから切る。逆にすると、切れ目にかかった鍵が伏せられずに残る
    return {"source": str(source), "session": HOME_PATH.sub(r"\1[利用者]", str(session)), "at": at,
            "text": redact(text[:READABLE])[:LONGEST], "prev": redact(prev[-LONGEST:])[-PREVIOUS:]}


def whole(text: str) -> str:
    """途中で切れた絵文字があると保存できないので、置き換える。"""
    return text.encode("utf-8", "replace").decode("utf-8")


def stamp(value) -> str | None:
    """秒、ミリ秒、ISO 8601、「2026/05/01 09:00」のどれかを、UTCのISO 8601にする。"""
    try:
        if isinstance(value, str) and not re.fullmatch(r"\d+(\.\d+)?", value.strip()):
            time = datetime.fromisoformat(value.strip().replace("/", "-").replace("Z", "+00:00"))
            time = time if time.tzinfo else time.astimezone()
        else:
            value = float(value)
            time = datetime.fromtimestamp(value / 1000 if value > 1e11 else value, timezone.utc)
        return time.astimezone(timezone.utc).isoformat() if time.year >= 2000 else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def json_lines(path: Path):
    """読めない行とファイルは飛ばす。"""
    try:
        with path.open(encoding="utf-8-sig", errors="replace") as lines:
            for line in lines:
                try:
                    value = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(value, dict):
                    yield value
    except OSError:
        return


def squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)[:200]


def block_text(content, kinds=("text",)) -> str | None:
    """本文。道具の結果が混じる発言はNone。"""
    if isinstance(content, str):
        return content
    if not isinstance(content, list) or any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return None
    return "\n".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") in kinds and isinstance(b.get("text"), str))


# --- Claude Code -----------------------------------------------------------
def claude_code(root: Path):
    seen, said, times = set(), defaultdict(Counter), defaultdict(list)
    for path in sorted((root / "projects").rglob("*.jsonl")):
        if "subagents" in path.parts:
            continue
        previous = ""
        for line, event in enumerate(json_lines(path)):
            if event.get("isSidechain") or event.get("isMeta") or event.get("isCompactSummary"):
                continue
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if event.get("type") == "assistant" and isinstance(content, list):
                previous = block_text(content) or previous
            elif event.get("type") == "user" and event.get("promptSource") not in ("sdk", "system"):
                session, mark = str(event.get("sessionId") or path.stem), str(event.get("uuid") or f"{path}:{line}")
                found = row("Claude Code", session, event.get("timestamp"), block_text(content), previous)
                if found:
                    said[session][squeeze(found["text"])] += 1
                    if mark not in seen:  # 再開や複製でできた会話には、同じ発言がもう一度入る
                        seen.add(mark)
                        times[squeeze(found["text"])].append(when(found["at"]))
                        yield found
    # 会話記録は初期設定だと30日で消える。入力履歴は残るので、消えた期間と、作業中に送った文をここから補う
    for entry in json_lines(root / "history.jsonl"):
        text, session = entry.get("display"), str(entry.get("sessionId") or "")
        if not isinstance(text, str) or COMMAND.match(text) or (session in said and ATTACHED.search(text)):
            continue
        found = row("Claude Code", session or f"{entry.get('project')}|{str(stamp(entry.get('timestamp')))[:10]}", entry.get("timestamp"), text)
        if not found:
            continue
        key = squeeze(found["text"])
        if session in said:
            said[session][key] -= 1
            if said[session][key] >= 0:
                continue
        elif not session and any(abs(when(found["at"]) - t) < timedelta(minutes=5) for t in times[key]):
            continue
        yield found


# --- Codex CLI -------------------------------------------------------------
def codex(root: Path):
    sessions = set()
    for folder in ("sessions", "archived_sessions"):
        for path in sorted((root / folder).rglob("*.jsonl")):
            meta, typed, fallback, previous = {}, [], [], ""
            for event in json_lines(path):
                payload = event.get("payload")
                if not isinstance(payload, dict):
                    continue
                if event.get("type") == "session_meta":
                    meta = meta or payload
                elif event.get("type") == "event_msg" and payload.get("type") == "user_message":
                    typed.append((event.get("timestamp"), payload.get("message"), previous))
                elif event.get("type") == "response_item" and payload.get("type") == "message":
                    text = block_text(payload.get("content"), ("input_text", "output_text", "text"))
                    if payload.get("role") == "assistant":
                        previous = text or previous
                    elif payload.get("role") == "user":
                        fallback.append((event.get("timestamp"), text, previous))
            origin = meta.get("source")
            session = str(meta.get("id") or meta.get("session_id") or path.stem)
            sessions.add(session)
            if isinstance(origin, dict) or origin == "exec":  # 下請けと自動実行
                continue
            for at, text, prev in typed or fallback:
                yield row("Codex", session, at, text, prev)
    for entry in json_lines(root / "history.jsonl"):
        session, text = str(entry.get("session_id") or entry.get("conversation_id")), entry.get("text")
        if isinstance(text, str) and not COMMAND.match(text) and session not in sessions:
            yield row("Codex", session, entry.get("ts"), text)


# --- 書き出し ---------------------------------------------------------------
def export_files(path: Path):
    """書き出しの中の conversations*.json を順に返す。zip、フォルダ、jsonのどれでもよい。"""
    wanted = re.compile(r"(^|/)conversations(-\d+)?\.json$")
    if path.is_dir():
        for file in sorted(path.rglob("*.json")):
            if wanted.search(file.as_posix()):
                yield json.loads(file.read_text(encoding="utf-8-sig"))
    elif path.suffix.lower() == ".zip" or zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for name in sorted(n for n in archive.namelist() if wanted.search(n)):
                yield json.loads(archive.read(name).decode("utf-8-sig"))
    else:
        yield json.loads(path.read_text(encoding="utf-8-sig"))


def exported(path: Path):
    talks = 0
    for data in export_files(path):
        for talk in data if isinstance(data, list) else data.get("conversations", []):
            try:
                reader = chatgpt if "mapping" in talk else claude_chat if "chat_messages" in talk else None
                if reader:
                    talks += 1
                    yield from list(reader(talk))
            except BROKEN:  # 壊れた会話が1つあっても、残りは数える
                continue
    if not talks:
        raise ValueError("ChatGPTかClaudeの会話が見つからない。書き出したzipをそのまま渡してください")


def chatgpt(talk: dict):
    """今見えている枝だけを、最後の発言から根へたどる。"""
    nodes, chain = talk.get("mapping") or {}, []
    node = nodes.get(talk.get("current_node")) or next(reversed(nodes.values()), None)
    while node and len(chain) <= len(nodes):
        chain.append(node.get("message") or {})
        node = nodes.get(node.get("parent"))
    previous = ""
    for message in reversed(chain):
        content = message.get("content") or {}
        if (message.get("metadata") or {}).get("is_visually_hidden_from_conversation") or content.get("content_type") not in ("text", "multimodal_text"):
            continue
        text = "\n".join(p if isinstance(p, str) else p.get("text") or "" for p in content.get("parts") or []
                         if isinstance(p, str) or (isinstance(p, dict) and p.get("content_type") == "audio_transcription"))
        role = (message.get("author") or {}).get("role")
        if role == "assistant":
            previous = text or previous
        elif role == "user":
            yield row("ChatGPT", talk.get("conversation_id") or talk.get("id") or id(talk), message.get("create_time") or talk.get("create_time"), text, previous)


def claude_chat(talk: dict):
    previous = ""
    for message in talk.get("chat_messages") or []:
        text = message.get("text") or block_text(message.get("content")) or ""
        if message.get("sender") == "assistant":
            previous = text or previous
        elif message.get("sender") == "human":
            yield row("Claude", talk.get("uuid") or id(talk), message.get("created_at") or talk.get("created_at"), text, previous)


def generic(path: Path):
    for i, entry in enumerate(json_lines(path)):
        yield row(entry.get("source") or "そのほか", entry.get("session") or f"{path.stem}-{i}", entry.get("at"), entry.get("text"), entry.get("prev"))


# --- まとめ -----------------------------------------------------------------
def collect(home: Path | None, exports, jsonls, local: bool = True, zone=None):
    base, notes, rows = home or Path.home(), [], []
    claude_root = base / ".claude" if home else Path(os.environ.get("CLAUDE_CONFIG_DIR") or base / ".claude")
    codex_root = base / ".codex" if home else Path(os.environ.get("CODEX_HOME") or base / ".codex")
    jobs = [("Claude Code", claude_code, claude_root), ("Codex", codex, codex_root)] if local else []
    jobs += [("書き出し", exported, Path(p).expanduser()) for p in exports]
    jobs += [("JSONL", generic, Path(p).expanduser()) for p in jsonls]
    for name, reader, path in jobs:
        if not path.exists():
            notes.append(f"{name}: 見つからない（{path}）")
            continue
        found = []
        try:
            for r in reader(path):
                if r:
                    found.append(r)
        except BROKEN as error:
            notes.append(f"{name}: {'途中から読めなかった' if found else '読めなかった'}（{path.name}: {error or type(error).__name__}）")
        rows += found
        days = sorted(when(r["at"]).astimezone(zone).date().isoformat() for r in found)
        span = f"、{days[0]}から{days[-1]}まで" if days else ""
        notes.append(f"{name}: {len(found):,}件{span}（{path.name}）")
    packed = sum(1 for _ in (codex_root / "sessions").rglob("*.jsonl.zst")) if local else 0
    if packed:
        notes.append(f"Codex: 圧縮された記録 {packed}本は読めない。zstd -d で戻すと数えられる")
    return drop_repeats(rows), notes


def drop_repeats(rows):
    """同じ書き出しを2回渡したときなど、同じ道具の同じ文が2秒以内に重なるものを1つにする。"""
    kept, last = [], {}
    for r in sorted(rows, key=lambda r: when(r["at"])):
        key, now = (r["source"], r["session"], r["text"]), when(r["at"])
        if key in last and now - last[key] <= timedelta(seconds=2):
            continue
        last[key] = now
        kept.append(r)
    return kept


def when(at: str) -> datetime:
    return datetime.fromisoformat(at)
