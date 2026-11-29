"""
Audit log (Part E) - one row per case in audit/audit_log.csv.

The row is written when the case is created and updated when the reviewer
decides (approve/reject), so each case always has exactly one row.

Columns asked for by the brief: complaint ID, rule, due date, model,
prompt version, decision, approver, time. Plus a few useful extras
(risk, status, trace_id to open the trace in Application Insights).
"""

import csv
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
AUDIT_FILE = os.path.join(ROOT, "audit", "audit_log.csv")

COLUMNS = [
    "complaint_id",
    "created_at",
    "product",
    "issue",
    "risk",
    "rule_cited",
    "due_date",
    "status",
    "model",
    "triage_prompt_version",
    "resolution_prompt_version",
    "decision",
    "approver",
    "approver_comment",
    "decided_at",
    "trace_id",
]


def _row_from_record(record):
    approval = record.get("approval") or {}
    if approval.get("status") in ("Approved", "Rejected"):
        decision = approval["status"]
    elif approval:
        decision = "Pending"
    else:
        decision = "Not required"   # Normal risk or Needs specialist review
    rule = (record["rule"]["regulation"] + " " + record["rule"]["paragraph"]).strip()
    return {
        "complaint_id": record["complaint"]["complaint_id"],
        "created_at": record["meta"]["created_at"],
        "product": record["triage"]["product"],
        "issue": record["triage"]["issue"],
        "risk": record["triage"]["risk"],
        "rule_cited": rule if record["rule"]["paragraph"] else "none (" + record["status"] + ")",
        "due_date": record["deadline"]["due_date"],
        "status": record["status"],
        "model": record["meta"]["model"],
        "triage_prompt_version": record["meta"]["triage_prompt_version"],
        "resolution_prompt_version": record["meta"]["resolution_prompt_version"],
        "decision": decision,
        "approver": approval.get("approver", ""),
        "approver_comment": approval.get("comment", ""),
        "decided_at": approval.get("decided_at", ""),
        "trace_id": record["meta"].get("trace_id", ""),
    }


def write_audit_row(record):
    """Insert the case's row, or replace it if the case is already in the log."""
    row = _row_from_record(record)
    rows = []
    if os.path.exists(AUDIT_FILE):
        with open(AUDIT_FILE, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["complaint_id"] != row["complaint_id"]:
                    rows.append(r)
    rows.append(row)

    os.makedirs(os.path.dirname(AUDIT_FILE), exist_ok=True)
    with open(AUDIT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return row
