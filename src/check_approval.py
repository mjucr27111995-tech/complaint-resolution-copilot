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


def apply_decision(case_id):
    """Read the reviewer's decision and update the case file + audit row.
    Returns (record, message)."""
    path = os.path.join(ROOT, "cases", case_id + ".json")
    with open(path, encoding="utf-8") as f:
        record = json.load(f)

    if not record.get("approval"):
        return record, "This case did not need approval. Status: " + record["status"]

    decision = get_decision(case_id)
    if decision is None or decision["status"] == "Pending":
        return record, "Still waiting for the reviewer."

    record["status"] = decision["status"]   # Approved or Rejected
    record["approval"]["status"] = decision["status"]
    record["approval"]["approver"] = decision["approver"]
    record["approval"]["comment"] = decision["comment"]
    record["approval"]["decided_at"] = decision["decided_at"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
    write_audit_row(record)   # update the case's audit row with the decision
    return record, decision["status"] + " by " + decision["approver"]


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python src/check_approval.py <complaint id>")
    case_id = sys.argv[1]
    record, message = apply_decision(case_id)
    print("Case", case_id, "-", message)
    approval = record.get("approval") or {}
    if approval.get("decided_at"):
        print("  Status:   ", record["status"])
        print("  Approver: ", approval["approver"])
        print("  Comment:  ", approval["comment"] or "(none)")
        print("  Decided:  ", approval["decided_at"])
        print("  Case file updated:", os.path.join(ROOT, "cases", case_id + ".json"))


if __name__ == "__main__":
    main()
