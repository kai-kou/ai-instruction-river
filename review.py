#!/usr/bin/env python3
"""AIに出した1年分の指示を、手元だけで集めて振り返る。

  python3 review.py --demo                      架空のデータで試す
  python3 review.py                             Claude CodeとCodexの記録を読む
  python3 review.py --export chatgpt.zip        ChatGPTやClaudeの書き出しも足す（何度でも書ける）

外部との通信はしない。結果は out/ に入る（見本は out-demo/）。
"""
import argparse
import json
import sys
import tempfile
import webbrowser
from collections import Counter
from datetime import date, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
import analyze
import build_page
import collect
import make_sample


def offset(text: str) -> float:
    value = float(text)
    if not -12 <= value <= 14:
        raise argparse.ArgumentTypeError("-12から14までの数で書いてください（日本は9）")
    return value


def mark(text: str) -> str:
    day, _, name = text.partition("=")
    try:
        if name and date.fromisoformat(day).isoformat() == day:
            return text
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("2026-10-01=名前 の形で書いてください")


def parse(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo", action="store_true", help="架空のデータで動かす")
    p.add_argument("--export", action="append", default=[], metavar="PATH", help="ChatGPTかClaudeの書き出し（zip、フォルダ、json）")
    p.add_argument("--jsonl", action="append", default=[], metavar="PATH", help="ほかの道具の記録。1行に at と text を持つJSONL")
    p.add_argument("--no-local", action="store_true", help="Claude CodeとCodexの記録を読まない")
    p.add_argument("--year", type=int, help="対象の年（省くと今年。1月と2月は前の年）")
    p.add_argument("--utc-offset", type=offset, help="時差。日本は9（省くと、このパソコンの時刻）")
    p.add_argument("--mark", action="append", type=mark, default=[], metavar="YYYY-MM-DD=名前", help="図に印を付ける日")
    p.add_argument("--title", default="", help="ページの題名")
    p.add_argument("--out", help="出力先のフォルダ（省くと out。見本は out-demo）")
    p.add_argument("--home", default="", help=argparse.SUPPRESS)
    p.add_argument("--open", action="store_true", help="できたページをブラウザで開く")
    return p.parse_args(argv)


def pick_year(years, today: date) -> int:
    """1月と2月は前の年を、それ以外は今年を振り返る。その年の記録がなければ、件数がいちばん多い年。"""
    wanted = today.year - (today.month <= 2)
    return wanted if wanted in years else max(years, key=lambda y: (years[y], y))


def run(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # 日本語を出せない端末でも止めない
            stream.reconfigure(errors="replace")
    args = parse(argv)
    out = Path(args.out or ("out-demo" if args.demo else "out")).expanduser()
    if args.demo and args.utc_offset is None:
        args.utc_offset = 9  # 見本は日本時間で作ってある
    zone = timezone(timedelta(hours=args.utc_offset)) if args.utc_offset is not None else None
    if args.demo:
        with tempfile.TemporaryDirectory() as folder:
            exports = make_sample.write(Path(folder), args.year or 2026)
            rows, notes = collect.collect(Path(folder), exports, [], True, zone)
    else:
        rows, notes = collect.collect(Path(args.home) if args.home else None, args.export, args.jsonl, not args.no_local, zone)
    for note in notes:
        print(note)
    rows = analyze.localize(rows, zone)
    years = Counter(r["time"].year for r in rows)
    if not years:
        print("\n指示が1件も見つかりませんでした。docs/collect.md で、記録の場所と書き出し方を確かめてください。")
        if (out / "summary.json").exists():
            print(f"{out} にあるのは、前に動かしたときの結果です。")
        return 1
    year = args.year or pick_year(years, date.today())
    others = "、".join(f"{y}年 {n:,}件" for y, n in sorted(years.items()) if y != year)
    if year not in years:
        print(f"\n{year}年の指示はありません。記録があるのは {others} です。--year で選んでください。")
        return 1
    rows = [r for r in rows if r["time"].year == year]
    if others:
        print(f"\nほかの年の記録: {others}（--year で選べる）")
    patterns = json.loads((Path(__file__).resolve().parent / "src" / "patterns.json").read_text(encoding="utf-8"))
    summary = analyze.analyze(rows, patterns)
    summary["demo"] = args.demo
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        print(f"\n出力先のフォルダを作れませんでした（{out}: {error.strerror}）。--out で別の場所を選んでください。")
        return 1
    build_page.write_private(out / "instructions.jsonl", "".join(json.dumps({k: v for k, v in r.items() if k != "time"}, ensure_ascii=False) + "\n" for r in rows))
    build_page.write_private(out / "summary.json", json.dumps(summary, ensure_ascii=False, indent=1))
    build_page.write_private(out / "candidates.md", analyze.candidates(rows, patterns))
    title = args.title or f"{year}年、AIに出した指示"
    build_page.write_private(out / "river.html", build_page.render(summary, title, args.mark))
    s = summary
    print(f"\n{year}年: {s['messages']:,}件の指示、{s['active_days']}日、最長{s['streak']}日連続、「続けて」は{s['go_on']:,}回")
    print(f"  {out / 'river.html'}         図と数字（指示の文は入らない）")
    print(f"  {out / 'candidates.md'}      ルールや自動化に回せそうな指示（文が入る。共有しない）")
    print(f"  {out / 'instructions.jsonl'}  伏せ字つきの指示とAIの返事の一部（文が入る。共有しない）")
    if args.open:
        webbrowser.open((out / "river.html").resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(run())
