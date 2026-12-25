"""2つの判定の一致率とCohenのκを、全体とラベル別に出す。

使い方: python3 src/kappa.py a.jsonl b.jsonl   （各行は {"n": 番号, "label": "REDO"}）
"""
import json
import sys
from collections import Counter
from pathlib import Path


def kappa(a: list, b: list) -> tuple[float, float]:
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in ca) / n**2
    return observed, 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def main(left: str, right: str) -> None:
    a, b = ({(r := json.loads(x))["n"]: r["label"] for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()} for p in (left, right))
    shared = sorted(a.keys() & b.keys())
    x, y = [a[n] for n in shared], [b[n] for n in shared]
    print("全体 n={} 一致率={:.3f} κ={:.3f}".format(len(shared), *kappa(x, y)))
    for label in sorted(set(x + y)):
        print(f"{label:10} κ={kappa([v == label for v in x], [v == label for v in y])[1]:.3f}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
