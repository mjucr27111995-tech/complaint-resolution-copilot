"""Compare triage eval v1 (before the fix) with the latest run."""

import json
import os

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
a = json.load(open(os.path.join(DIR, "triage_summary_v1.json")))
b = json.load(open(os.path.join(DIR, "triage_summary.json")))

print(f"{'metric':<26} {a['prompt_version']:>10} {b['prompt_version']:>10}")
for k in ["product_accuracy", "issue_accuracy", "issue_valid_for_product"]:
    print(f"{k:<26} {a[k]:>10.0%} {b[k]:>10.0%}")
for p in b["by_product"]:
    print(f"  issue accuracy - {p[:30]:<30} {a['by_product'][p]['issue_accuracy']:>6.0%} {b['by_product'][p]['issue_accuracy']:>10.0%}")
print(f"{'risk High (of 30)':<26} {a['risk_high']:>10} {b['risk_high']:>10}")
