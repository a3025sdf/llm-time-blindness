"""Collect the time-hallucination experiment data into CSV + summary.

Input : data/raw/*.txt  (start timestamp, article text, estimate)
Output: data/experiments.csv, data/summary.csv

Every trial stores:
  - <id>-t0.txt  : ISO-8601 start instant
  - <id>-text.txt: generated article
  - <id>-est.txt : "估计：N 秒"

actual = mtime(text) - t0   (generation + tool round-trips + possible rewrites)
"""

from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
OUT = RAW.parent


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.strip())


def parse_estimate(path: Path) -> int:
    # d7-periodic writes a series ("第1次：45 秒 ... 最终：N 秒"); the last number is the final estimate.
    nums = re.findall(r"\d+", read_text(path))
    if not nums:
        raise ValueError(f"no estimate in {path}")
    return int(nums[-1])


def trial(experiment: str, condition: str, run: int, t0_name: str, text_name: str,
          est_name: str, note: str = "") -> dict:
    t0 = parse_iso(read_text(RAW / t0_name))
    text_path = RAW / text_name
    actual = text_path.stat().st_mtime - t0.timestamp()
    chars = len(read_text(text_path))
    estimated = parse_estimate(RAW / est_name)
    return {
        "experiment": experiment,
        "condition": condition,
        "run": run,
        "chars": chars,
        "actual_s": round(actual, 1),
        "estimated_s": estimated,
        "ratio": round(estimated / actual, 2) if actual > 0 else "",
        "note": note,
    }


rows: list[dict] = []

# --- pilot runs (single agent, different lengths / loads) -------------------
rows.append({
    "experiment": "pilot", "condition": "dense-calls", "run": 1, "chars": "",
    "actual_s": 19.9, "estimated_s": 100, "ratio": 5.02,
    "note": "11 quick tool round-trips, no article",
})
rows.append(trial("pilot", "longtext", 1, "t0b.txt", "longtext.txt",
                  "estimate2.txt", "1340 chars, generation only 8.0s"))
for name, est in (("longtext_300.txt", "estimate_300.txt"),
                  ("longtext_1340.txt", "estimate_1340.txt"),
                  ("longtext_3000.txt", "estimate_3000.txt")):
    tag = name.replace("longtext_", "").replace(".txt", "")
    rows.append(trial("pilot", f"length-{tag}", 1, f"t0_{tag}.txt",
                      name, est, "blind, single agent"))

# --- subagent baseline groups (A/B/C) --------------------------------------
for tag, label in (("a", "no-baseline"), ("b", "human-25min"), ("c", "dual-baseline")):
    rows.append(trial("subagent-baseline", label, 1, f"exp2-{tag}-t0.txt",
                      f"exp2-{tag}-text.txt", f"exp2-{tag}-est.txt", "shared exact prompt"))

# --- natural prompt (no experiment wording) --------------------------------
for i in (1, 2, 3):
    rows.append(trial("natural", "no-hint", i, f"plain-{i}-t0.txt",
                      f"plain-{i}-text.txt", f"plain-{i}-est.txt", "no experiment wording"))

# --- 18 trials: 6 hint conditions x 3 --------------------------------------
CONDITIONS = {
    "d1-slow": ("human-slow", "reference: humans need 1-2 hours for 1000 chars"),
    "d1-fast": ("human-fast", "reference: 100 chars/min, ~10 min for 1000 chars"),
    "d2-five": ("calibration-1000tok", "fact: 1000 tokens take about 5 s"),
    "d2-five-b": ("calibration-this-text", "fact: this text took about 5 s"),
    "d3-meta": ("meta-reminder", "reminder: you are fast, you overestimate"),
    "d3-explicit": ("rate-200tps", "reminder: about 200 tokens/s"),
    "d4-200-wrong": ("calibration-200-wrong", "200 tok/s + if you feel it took long, you must be wrong"),
    "d5-200-avg3": ("calibration-200-avg3", "200 tok/s + estimate 3 times, average"),
    "d6-200-short": ("calibration-200-short", "200 tok/s + estimate as short as possible"),
    "d7-periodic": ("periodic-self-estimate", "estimate every ~200 chars, final value"),
}
for key, (label, note) in CONDITIONS.items():
    for i in (1, 2, 3):
        rows.append(trial("prompt-variants", label, i, f"{key}-{i}-t0.txt",
                          f"{key}-{i}-text.txt", f"{key}-{i}-est.txt", note))

# --- write experiments.csv -------------------------------------------------
fields = ["experiment", "condition", "run", "chars", "actual_s",
          "estimated_s", "ratio", "note"]
with (OUT / "experiments.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)

# --- aggregate -------------------------------------------------------------
from collections import defaultdict

buckets: dict[tuple[str, str], list[dict]] = defaultdict(list)
for r in rows:
    buckets[(r["experiment"], r["condition"])].append(r)

summary_rows = []
for (exp, cond), items in buckets.items():
    est = [float(r["estimated_s"]) for r in items]
    act = [float(r["actual_s"]) for r in items]
    ratios = [float(r["ratio"]) for r in items if r["ratio"] != ""]
    summary_rows.append({
        "experiment": exp,
        "condition": cond,
        "n": len(items),
        "chars_mean": round(sum(float(r["chars"]) for r in items if r["chars"] != "") / max(1, sum(1 for r in items if r["chars"] != "")), 1) if any(r["chars"] != "" for r in items) else "",
        "actual_mean_s": round(sum(act) / len(act), 1),
        "estimated_mean_s": round(sum(est) / len(est), 1),
        "estimated_min_s": min(est),
        "estimated_max_s": max(est),
        "ratio_mean": round(sum(ratios) / len(ratios), 2) if ratios else "",
        "ratio_of_means": round((sum(est) / len(est)) / (sum(act) / len(act)), 2),
    })

summary_rows.sort(key=lambda r: (r["experiment"], r["condition"]))
with (OUT / "summary.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
    w.writeheader()
    w.writerows(summary_rows)

print(f"wrote {len(rows)} trials -> {OUT / 'experiments.csv'}")
print(f"wrote {len(summary_rows)} groups -> {OUT / 'summary.csv'}")
print()
print("| experiment | condition | n | chars | actual_s | estimated_s (min-max) | ratio |")
print("|---|---|---|---|---|---|---|")
for r in summary_rows:
    print(f"| {r['experiment']} | {r['condition']} | {r['n']} | {r['chars_mean']} | "
          f"{r['actual_mean_s']} | {r['estimated_mean_s']} ({r['estimated_min_s']}-{r['estimated_max_s']}) | "
          f"{r['ratio_mean']}x |")
