"""
Approval flow (Part D) - local side.

create_pending(case_record) -> {"approve_url", "reject_url"}
    Saves a Pending approval (with a one-time secret token) to blob storage
    approvals/<case id>.json. The approval page on the Function App reads it.

request_approval(case_record)
    create_pending + asks the Logic App to email the reviewer.

get_decision(case_id) -> the approval record (status Pending / Approved / Rejected,
    comment, approver, decided_at) or None
"""

import html
import json
import os
import secrets
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
load_dotenv(os.path.join(ROOT, ".env"))

PAGE_URL = os.environ["APPROVAL_PAGE_URL"]


def _container():
    service = BlobServiceClient.from_connection_string(os.environ["APPROVAL_STORAGE_CONNECTION_STRING"])
    return service.get_container_client("approvals")


def create_pending(record):
    case_id = record["complaint"]["complaint_id"]
    token = secrets.token_urlsafe(24)   # one-time secret, only in the email links

    pending = {
        "case_id": case_id,
        "token": token,
        "status": "Pending",
        "requested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {
            "complaint_excerpt": record["complaint"]["text"][:600],
            "product": record["triage"]["product"],
            "issue": record["triage"]["issue"],
            "risk": record["triage"]["risk"],
            "risk_reason": record["triage"]["risk_reason"],
            "regulation": record["rule"]["regulation"],
            "paragraph": record["rule"]["paragraph"],
            "due_date": record["deadline"]["due_date"],
            "draft_reply": record["draft_reply"],
        },
    }
    _container().get_blob_client(case_id + ".json").upload_blob(json.dumps(pending), overwrite=True)

    base = PAGE_URL + "?case=" + urllib.parse.quote(case_id) + "&token=" + token
    return {"approve_url": base + "&decision=approve", "reject_url": base + "&decision=reject"}


def _email_html(record, links):
    """The approval email the reviewer receives."""
    t = record["triage"]
    r = record["rule"]
    rows = [
        ("Product", t["product"]),
        ("Issue", t["issue"]),
        ("Risk", t["risk"] + " - " + t["risk_reason"]),
        ("Rule", r["regulation"] + " " + r["paragraph"]),
        ("Due date", record["deadline"]["due_date"]),
    ]
    table = "".join(
        "<tr><td style='padding:4px 10px;font-weight:bold'>" + html.escape(k) + "</td>"
        "<td style='padding:4px 10px'>" + html.escape(str(v)) + "</td></tr>" for k, v in rows
    )
    return (
        "<div style='font-family:Segoe UI,Arial,sans-serif'>"
        "<h2>High-risk complaint needs your approval</h2>"
        "<p>Case <b>" + html.escape(record["complaint"]["complaint_id"]) + "</b></p>"
        "<p><i>" + html.escape(record["complaint"]["text"][:400]) + "</i></p>"
        "<table>" + table + "</table>"
        "<h3>Draft reply to the customer</h3>"
        "<p style='background:#f5f5f5;padding:10px'>" + html.escape(record["draft_reply"]) + "</p>"
        "<p><a href='" + links["approve_url"] + "' style='background:#2e7d32;color:#fff;padding:10px 18px;text-decoration:none'>Approve</a>"
        " &nbsp; "
        "<a href='" + links["reject_url"] + "' style='background:#c62828;color:#fff;padding:10px 18px;text-decoration:none'>Reject</a></p>"
        "<p style='color:#777'>Each link opens a page where you confirm and can add a comment (required to reject).</p>"
        "</div>"
    )


def request_approval(record):
    """Create the pending approval and ask the Logic App to email the reviewer."""
    links = create_pending(record)
    payload = {
        "case_id": record["complaint"]["complaint_id"],
        "to": os.environ["REVIEWER_EMAIL"],
        "subject": "[Approval needed] High-risk complaint " + record["complaint"]["complaint_id"],
        "html": _email_html(record, links),
    }
    request = urllib.request.Request(
        os.environ["LOGIC_APP_APPROVAL_URL"],
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        reply = json.loads(response.read().decode("utf-8"))
    return {
        "status": "Pending",
        "requested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sent_via": "Logic App complaint-copilot-approval (Azure Communication Services Email)",
        "logic_app_reply": reply.get("status"),
    }


def get_decision(case_id):
    try:
        data = _container().get_blob_client(case_id + ".json").download_blob().readall()
    except Exception:
        return None
    record = json.loads(data)
    record.pop("token", None)   # never copy the secret into the case file
    return record
