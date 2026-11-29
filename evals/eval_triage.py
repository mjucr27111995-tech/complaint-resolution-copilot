"""
Eval 1 (Part F): Triage Agent on the 30 held-back complaints (data/eval.csv).

Compares the agent's Product and Issue with the real CFPB labels.

Usage:
    .venv\\Scripts\\python evals/eval_triage.py

Output:
    evals/results/triage_results.csv   one row per complaint
    evals/results/triage_summary.json  accuracy numbers
"""

import collections
import csv
import json
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from triage_agent import PROMPT_VERSION, triage  # noqa: E402

OUT_DIR = os.path.join(ROOT, "evals", "results")


def main():
    # optional: python evals/eval_triage.py data/eval_fresh.csv fresh
    data_file = sys.argv[1] if len(sys.argv) > 1 else os.path.join("data", "eval.csv")
    suffix = ("_" + sys.argv[2]) if len(sys.argv) > 2 else ""
    with open(os.path.join(ROOT, data_file), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    results = []
    for i, r in enumerate(rows, start=1):
        out = triage(r["Consumer complaint narrative"])
        results.append({
            "complaint_id": r["Complaint ID"],
            "cfpb_product": r["Product"],
            "agent_product": out["product"],
            "product_match": out["product"] == r["Product"],
            "cfpb_issue": r["Issue"],
            "agent_issue": out["issue"],
            "issue_match": out["issue"] == r["Issue"],
            "issue_valid_for_product": out["issue_valid_for_product"],
            "risk": out["risk"],
            "llm_risk": out["llm_risk"],
            "keyword_hits": ", ".join(out["keyword_hits"]),
        })
        print(f"{i:2}/{len(rows)}  product {'OK ' if results[-1]['product_match'] else 'X  '}"
              f" issue {'OK ' if results[-1]['issue_match'] else 'X  '} risk {out['risk']:<6}  {r['Complaint ID']}")

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "triage_results" + suffix + ".csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    # Summary
    n = len(results)
    summary = {
        "prompt_version": PROMPT_VERSION,
        "complaints": n,
        "product_accuracy": sum(r["product_match"] for r in results) / n,
        "issue_accuracy": sum(r["issue_match"] for r in results) / n,
        "issue_valid_for_product": sum(r["issue_valid_for_product"] for r in results) / n,
        "risk_high": sum(r["risk"] == "High" for r in results),
        "risk_high_from_llm": sum(r["llm_risk"] == "High" for r in results),
        "risk_raised_by_keywords_only": sum(r["risk"] == "High" and r["llm_risk"] == "Normal" for r in results),
        "by_product": {},
        "issue_confusions": [],
    }
    for product in sorted(set(r["cfpb_product"] for r in results)):
        sub = [r for r in results if r["cfpb_product"] == product]
        summary["by_product"][product] = {
            "n": len(sub),
            "product_accuracy": sum(r["product_match"] for r in sub) / len(sub),
            "issue_accuracy": sum(r["issue_match"] for r in sub) / len(sub),
        }
    confusions = collections.Counter(
        (r["cfpb_issue"], r["agent_issue"]) for r in results if not r["issue_match"]
    )
    for (expected, got), count in confusions.most_common():
        summary["issue_confusions"].append({"cfpb": expected, "agent": got, "count": count})

    with open(os.path.join(OUT_DIR, "triage_summary" + suffix + ".json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print()
    print(f"Product accuracy: {summary['product_accuracy']:.0%}   Issue accuracy: {summary['issue_accuracy']:.0%}"
          f"   Issue valid for product: {summary['issue_valid_for_product']:.0%}")
    for p, s in summary["by_product"].items():
        print(f"  {p[:45]:<45} n={s['n']}  product {s['product_accuracy']:.0%}  issue {s['issue_accuracy']:.0%}")
    print(f"Risk High: {summary['risk_high']}/{n}  (LLM said High: {summary['risk_high_from_llm']},"
          f" raised by keywords only: {summary['risk_raised_by_keywords_only']})")
    print("Issue mismatches (CFPB -> agent):")
    for c in summary["issue_confusions"]:
        print(f"  {c['count']}x  {c['cfpb']}  ->  {c['agent']}")


if __name__ == "__main__":
    main()
