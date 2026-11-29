"""
Check the reviewer's decision for a case and update the case record.

Usage:
    .venv\\Scripts\\python src/check_approval.py <complaint id>

Pending  -> nothing changes yet
Approved -> case status "Approved"
Rejected -> case status "Rejected" + the reviewer's comment
"""

import json
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from approval import get_decision  # noqa: E402
from audit import write_audit_row  # noqa: E402


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python src/check_approval.py <complaint id>")
    case_id = sys.argv[1]
    path = os.path.join(ROOT, "cases", case_id + ".json")
    with open(path, encoding="utf-8") as f:
        record = json.load(f)

    if not record.get("approval"):
        print("Case", case_id, "did not need approval. Status:", record["status"])
        return

    decision = get_decision(case_id)
    if decision is None or decision["status"] == "Pending":
        print("Case", case_id, "- still waiting for the reviewer. Status:", record["status"])
        return

    record["status"] = decision["status"]   # Approved or Rejected
    record["approval"]["status"] = decision["status"]
    record["approval"]["approver"] = decision["approver"]
    record["approval"]["comment"] = decision["comment"]
    record["approval"]["decided_at"] = decision["decided_at"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
    write_audit_row(record)   # update the case's audit row with the decision

    print("Case", case_id)
    print("  Status:   ", record["status"])
    print("  Approver: ", decision["approver"])
    print("  Comment:  ", decision["comment"] or "(none)")
    print("  Decided:  ", decision["decided_at"])
    print("  Case file updated:", path)


if __name__ == "__main__":
    main()
