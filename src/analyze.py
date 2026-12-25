"""指示を数え、図のもとになる集計と、ルールに回す候補を作る。

型の定義は src/patterns.json。1つの指示が複数の型に当たるときは、先に書いた型へ入れる。
集計（summary.json）には数だけを入れ、指示の文は入れない。
"""
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import median

from collect import when

WINDOW = timedelta(hours=24)
MIN_LENGTH = 12  # 「続けてください」などの短い文は、使い回しとみなさない
GO_ON = re.compile(  # 「続けて」と、同じ意味の短い返事
    r"((はい|ok|okay|了解(です)?|では|それでは)[、,。.\s]*)?((続けて|つづけて)(ください|下さい|お願いします|ね)?|続き(を|お願いします|をお願いします)?|(please )?(continue|keep going|go on)( please)?)[\s。.!！]*",
    re.IGNORECASE)
CLEAR = {"key": "clear", "name": "そのつどの指示", "color": "#2c7183"}


def localize(rows, zone=None):
    return sorted((dict(r, time=when(r["at"]).astimezone(zone)) for r in rows), key=lambda r: r["time"])


def normalize(text: str) -> str:
    return re.sub(r"\W+", "", unicodedata.normalize("NFKC", text)).lower()[:200]


def find_fanout(rows) -> set[int]:
    """24時間以内に、同じ文が2つ以上の会話へ入ったもの。"""
    groups, found = defaultdict(list), set()
    for i, r in enumerate(rows):
        key = normalize(r["text"])
        if len(key) >= MIN_LENGTH:
            groups[key].append(i)
    for ids in groups.values():
        start = 0
        while start < len(ids):
            end = start
            while end < len(ids) and rows[ids[end]]["time"] - rows[ids[start]]["time"] < WINDOW:
                end += 1
            if len({rows[i]["session"] for i in ids[start:end]}) > 1:
                found.update(ids[start:end])
            start = end
    return found


def classify(text: str, is_fanout: bool, patterns) -> str:
    for p in patterns:
        if p.get("fanout"):
            if is_fanout:
                return p["key"]
        elif sum(bool(re.search(e, text.strip(), re.IGNORECASE)) for e in p["all"]) >= p["min"]:
            return p["key"]
    return CLEAR["key"]


def label(rows, patterns):
    fanout = find_fanout(rows)
    return [classify(r["text"], i in fanout, patterns) for i, r in enumerate(rows)]


def streak(days) -> int:
    best = run = 0
    previous = None
    for day in sorted(days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        best, previous = max(best, run), day
    return best


def analyze(rows, patterns) -> dict:
    keys, series = label(rows, patterns), [CLEAR] + [{k: p[k] for k in ("key", "name", "color")} for p in patterns]
    weeks, months, heat, per_source = defaultdict(Counter), defaultdict(Counter), [[0] * 24 for _ in range(7)], defaultdict(list)
    for r, key in zip(rows, keys):
        day = r["time"].date()
        weeks[day - timedelta(days=day.weekday())][key] += 1
        months[r["time"].strftime("%Y-%m")][r["source"]] += 1
        heat[day.weekday()][r["time"].hour] += 1
        per_source[r["source"]].append(day)
    table, week = [], min(weeks)
    while week <= max(weeks):
        table.append([week.isoformat()] + [weeks[week][s["key"]] for s in series])
        week += timedelta(days=7)
    first, last = rows[0]["time"].date(), rows[-1]["time"].date()
    middle = first + (last - first) / 2
    hours = [sum(d[h] for d in heat) for h in range(24)]
    days = Counter(r["time"].date() for r in rows)
    sources = sorted(per_source, key=lambda s: -len(per_source[s]))
    year = first.year
    return {
        "messages": len(rows), "sessions": len({(r["source"], r["session"]) for r in rows}),
        "first": first.isoformat(), "last": last.isoformat(),
        "active_days": len(days), "streak": streak(days),
        "busy_hour": hours.index(max(hours)), "busy_day": [max(days, key=days.get).isoformat(), max(days.values())],
        "night": sum(hours[22:] + hours[:5]) / len(rows),
        "sources": [{"name": s, "count": len(per_source[s]), "first": min(per_source[s]).isoformat(), "last": max(per_source[s]).isoformat()} for s in sources],
        "months": [[f"{year}-{m:02d}"] + [months[f"{year}-{m:02d}"][s] for s in sources] for m in range(1, 13)],
        "go_on": sum(bool(GO_ON.fullmatch(r["text"].strip())) for r in rows),
        "repeat": sum(k != "clear" for k in keys) / len(rows),
        "halves": [half(rows, keys, series, lambda d: d <= middle), half(rows, keys, series, lambda d: d > middle)],
        "middle": middle.isoformat(), "series": series, "weeks": table, "heat": heat,
    }


def half(rows, keys, series, inside) -> dict:
    picked = [(r, k) for r, k in zip(rows, keys) if inside(r["time"].date())]
    if not picked:
        return {"count": 0, "length": 0, "share": {}}
    count = Counter(k for _, k in picked)
    return {"count": len(picked), "length": median(len(r["text"]) for r, _ in picked),
            "share": {s["key"]: count[s["key"]] / len(picked) for s in series}}


def candidates(rows, patterns) -> str:
    """くり返した指示を多い順に並べる。文が入るので、手元だけで使う。"""
    keys, groups = label(rows, patterns), defaultdict(list)
    for r in rows:
        groups[normalize(r["text"])].append(r)
    names = {p["key"]: p["name"] for p in patterns}
    lines = ["# ルールや自動化に回せそうな指示", "", "あなたの指示の文が入っています。共有しないでください。", "",
             "## 同じ文を3回以上", "", "| 回数 | 会話の数 | 期間 | 文 |", "|---:|---:|---|---|"]
    repeated = sorted((g for k, g in groups.items() if k and len(g) >= 3), key=lambda g: -len(g))[:30]
    lines += [f"| {len(g)} | {len({r['session'] for r in g})} | {g[0]['time']:%m/%d}〜{g[-1]['time']:%m/%d} | {cell(g[0]['text'])} |" for g in repeated] or ["| 0 | | | なし |"]
    for key in ("redo", "remind", "check"):
        if key in names:
            picked = [r for r, k in zip(rows, keys) if k == key]
            lines += ["", f"## {names[key]}（{len(picked)}件のうち、新しい順に20件）", ""] + [f"- {r['time']:%m/%d} {cell(r['text'])}" for r in picked[:-21:-1]]
    return "\n".join(lines) + "\n"


def cell(text: str) -> str:
    text = re.sub(r"\s+", " ", text).replace("|", "｜")
    return text[:120] + ("…" if len(text) > 120 else "")
