"""集計から、数字だけのページを1枚作る。指示の文は受け取らない。"""
import html
import json
import os
from pathlib import Path


def render(summary: dict, title: str, marks=()) -> str:
    data = dict(summary, title=title, marks=[dict(zip(("day", "name"), m.split("=", 1))) for m in marks])
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = Path(__file__).with_name("template.html").read_text(encoding="utf-8")
    return page.replace("__TITLE__", html.escape(title)).replace("__DATA__", payload)


def write_private(path: Path, text: str) -> None:
    """自分だけが読める権限で書く（Windowsではフォルダの権限に従う）。"""
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
    if os.name == "posix":
        os.chmod(path, 0o600)
