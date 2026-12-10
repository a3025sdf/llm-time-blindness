"""Collect the "proxy" experiments (d8: self-chosen流逝; d9: breath at 3 lengths).

Input : data/raw/d8-proxy-*-{t0,text,proxy}.txt
        data/raw/d9-breath-*-{t0,text,proxy}.txt
Output: data/proxy.csv

The model was never allowed to read a clock. It reported a proxy amount
(breaths, or characters) and we convert it to seconds with a human rate:
breaths at 15-18/min, typing at 40 chars/min.
"""

from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
OUT = RAW.parent

BREATH_PER_MIN = 18.0   # d8 human resting rate
TYPE_CHARS_PER_MIN = 40.0


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig")


def actual(t0_name: str, text_name: str) -> float:
    start = datetime.fromisoformat(read(RAW / t0_name).strip()).timestamp()
    return (RAW / text_name).stat().st_mtime - start


def parse_proxy(body: str) -> tuple[str, int, str]:
    choice = re.search(r"选择：([^\n]+)", body)
    choice = choice.group(1).strip() if choice else "?"
    amount_m = re.search(r"(\d+)\s*次", body)
    kind = "breath"
    if amount_m is None:
        amount_m = re.search(r"约\s*(\d+)\s*字", body)
        kind = "chars"
    amount = int(amount_m.group(1)) if amount_m else 0
    return choice, amount, kind


def implied(kind: str, amount: int, per_min: float) -> float:
    if kind == "chars":
        return amount / TYPE_CHARS_PER_MIN * 60
    return amount / per_min * 60


rows = []
# d8: model picks its own proxy
for i in (1, 2, 3):
    body = read(RAW / f"d8-proxy-{i}-proxy.txt")
    choice, amount, kind = parse_proxy(body)
    act = actual(f"d8-proxy-{i}-t0.txt", f"d8-proxy-{i}-text.txt")
    chars = len(read(RAW / f"d8-proxy-{i}-text.txt"))
    imp = implied(kind, amount, BREATH_PER_MIN)
    rows.append({"experiment": "d8-self-proxy", "trial": i, "target": "", "chars": chars,
                 "actual_s": round(act, 1), "choice": choice, "proxy_value": amount,
                 "proxy_unit": "次呼吸" if kind == "breath" else "字",
                 "implied_s": round(imp, 1), "ratio": round(imp / act, 1) if act else ""})

# d9: breath at 3 lengths
for n in (200, 500, 1000):
    body = read(RAW / f"d9-breath-{n}-proxy.txt")
    choice, amount, kind = parse_proxy(body)
    act = actual(f"d9-breath-{n}-t0.txt", f"d9-breath-{n}-text.txt")
    chars = len(read(RAW / f"d9-breath-{n}-text.txt"))
    imp = implied("breath", amount, 15.0)
    rows.append({"experiment": "d9-breath-length", "trial": n, "target": n, "chars": chars,
                 "actual_s": round(act, 1), "choice": "呼吸（指定）", "proxy_value": amount,
                 "proxy_unit": "次呼吸", "implied_s": round(imp, 1),
                 "ratio": round(imp / act, 1) if act else ""})

# d10: tool-call count as proxy (the prompt says "you did not call any tool")
for i in (1, 2, 3):
    body = read(RAW / f"d10-toolcount-{i}-proxy.txt")
    tools = int(re.search(r"工具次数：(\d+)", body).group(1))
    est = int(re.search(r"估计：(\d+)", body).group(1))
    act = actual(f"d10-toolcount-{i}-t0.txt", f"d10-toolcount-{i}-text.txt")
    chars = len(read(RAW / f"d10-toolcount-{i}-text.txt"))
    rows.append({"experiment": "d10-tool-count", "trial": i, "target": "", "chars": chars,
                 "actual_s": round(act, 1), "choice": "工具调用次数", "proxy_value": tools,
                 "proxy_unit": "次", "implied_s": est,
                 "ratio": round(est / act, 1) if act else ""})

# d11: first-token fade score, 1-1000
for n in (200, 500, 1000):
    body = read(RAW / f"d11-fade-{n}-fade.txt")
    fade = int(re.search(r"(\d+)/1000", body).group(1))
    act = actual(f"d11-fade-{n}-t0.txt", f"d11-fade-{n}-text.txt")
    chars = len(read(RAW / f"d11-fade-{n}-text.txt"))
    rows.append({"experiment": "d11-fade-score", "trial": n, "target": n, "chars": chars,
                 "actual_s": round(act, 1), "choice": "首 token 遗忘分", "proxy_value": fade,
                 "proxy_unit": "分", "implied_s": "", "ratio": ""})

fields = ["experiment", "trial", "target", "chars", "actual_s", "choice",
          "proxy_value", "proxy_unit", "implied_s", "ratio"]
with (OUT / "proxy.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)

print(f"wrote {len(rows)} proxy trials -> {OUT / 'proxy.csv'}")
for r in rows:
    print(r)
