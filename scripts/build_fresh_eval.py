"""
Build a FRESH held-out set of 30 complaints (data/eval_fresh.csv).

Why: the original 30 eval rows were used to tune the Triage prompt (v2, v3),
so they are no longer "never seen". This set is drawn from the same March
2026 file, excluding all 100 complaints already used, with the same mix
(10 per product, mostly error-type issues plus some off-topic ones) and a
different random seed. It is scored once and the prompt is not changed after.

Usage:
    python scripts/build_fresh_eval.py <path to CCDB_Export_16_March_2026.csv>
"""

import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_dataset as bd  # reuse the same filters, issue mix and synthetic columns  # noqa: E402

SEED = 2027
PLAN = {
    bd.CREDIT_CARD: {"total": 10, "priority": 7},
    bd.CHECKING: {"total": 10, "priority": 7},
    bd.MONEY_TRANSFER: {"total": 10, "priority": 8},
}


def main():
    rng = random.Random(SEED)
    root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

    used = set()
    with open(os.path.join(root, "data", "complaints_100.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            used.add(r["Complaint ID"])

    columns, candidates = bd.load_candidates(sys.argv[1])
    rows = []
    for product, plan in PLAN.items():
        pool = [r for r in candidates[product] if r["Complaint ID"] not in used]
        priority = [r for r in pool if r["Issue"] in bd.PRIORITY_ISSUES[product]]
        other = [r for r in pool if r["Issue"] not in bd.PRIORITY_ISSUES[product]]
        picked = rng.sample(priority, plan["priority"]) + rng.sample(other, plan["total"] - plan["priority"])
        for r in picked:
            bd.add_synthetic(rng, r)
        rows += picked

    out = os.path.join(root, "data", "eval_fresh.csv")
    bd.write_csv(out, columns + bd.SYNTH_COLUMNS, rows)
    overlap = used & {r["Complaint ID"] for r in rows}
    print("Wrote", len(rows), "rows to", out, "| overlap with the original 100:", len(overlap))


if __name__ == "__main__":
    main()
