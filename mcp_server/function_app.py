"""
MCP server on Azure Functions (Part C) - exposes the deadline tool to agents.

MCP endpoint (streamable HTTP):
    https://<function-app>.azurewebsites.net/runtime/webhooks/mcp
Protected by the Functions system key "mcp_extension", sent in the
x-functions-key header.

The calculation itself is in deadline_tool.py (the same tested code as
src/deadline_tool.py, copied in by scripts/deploy_mcp_server.ps1).
"""

import html
import json
import os
from datetime import datetime, timezone

import azure.functions as func
from azure.storage.blob import BlobServiceClient

from deadline_tool import calculate_deadline

app = func.FunctionApp()

APPROVALS_CONTAINER = "approvals"


@app.mcp_tool()
@app.mcp_tool_property(arg_name="rule", description="Which regulation applies: 'Reg E' (bank accounts, money transfers) or 'Reg Z' (credit cards).", is_required=True)
@app.mcp_tool_property(arg_name="error_reported_date", description="Date the customer reported the error to the bank, as YYYY-MM-DD.", is_required=True)
@app.mcp_tool_property(arg_name="new_account", description="true if the account was opened in the last 30 days, otherwise false. Only used for Reg E.", is_required=True)
def calculate_deadline_tool(rule: str, error_reported_date: str, new_account: bool) -> str:
    """Calculate the bank's response deadline under Reg E 1005.11 or Reg Z 1026.13.
    Skips weekends and US federal holidays. Returns the due date, the paragraph
    it comes from, and the working (start date, days counted, holidays skipped)."""
    if isinstance(new_account, str):
        new_account = new_account.strip().lower() == "true"
    try:
        result = calculate_deadline(rule, error_reported_date, new_account)
    except ValueError as e:
        return json.dumps({"error": str(e)})
    return json.dumps(result)


# ============================================================================
# Approval page (Part D)
#
# The Logic App emails the reviewer two links to this page:
#     GET  /api/approval?case=<id>&token=<secret>&decision=approve|reject
# The reviewer sees the case, picks Approve/Reject, adds a comment, submits:
#     POST /api/approval
# The decision is saved to blob storage: approvals/<case id>.json
# The token is a one-time secret per case, created by run_case.py.
# ============================================================================

def _approvals():
    service = BlobServiceClient.from_connection_string(os.environ["AzureWebJobsStorage"])
    return service.get_container_client(APPROVALS_CONTAINER)


def _load(case_id):
    try:
        return json.loads(_approvals().get_blob_client(case_id + ".json").download_blob().readall())
    except Exception:
        return None


def _page(title, body):
    return func.HttpResponse(
        "<!DOCTYPE html><html><head><meta charset='utf-8'><title>" + html.escape(title) + "</title>"
        "<style>body{font-family:Segoe UI,Arial,sans-serif;max-width:760px;margin:30px auto;padding:0 16px;color:#222}"
        "table{border-collapse:collapse;width:100%}td{border-bottom:1px solid #ddd;padding:6px;vertical-align:top}"
        "td:first-child{font-weight:600;width:150px}textarea,input[type=text]{width:100%;padding:6px}"
        ".reply{background:#f5f5f5;padding:10px;white-space:pre-wrap}button{padding:8px 18px;margin-top:10px}</style>"
        "</head><body>" + body + "</body></html>",
        mimetype="text/html",
    )


def _case_table(rec):
    s = rec["summary"]
    rows = [
        ("Complaint", s.get("complaint_excerpt", "")),
        ("Product", s.get("product", "")),
        ("Issue", s.get("issue", "")),
        ("Risk", s.get("risk", "") + " - " + s.get("risk_reason", "")),
        ("Rule", s.get("regulation", "") + " " + s.get("paragraph", "")),
        ("Due date", s.get("due_date", "")),
    ]
    out = "<table>"
    for k, v in rows:
        out += "<tr><td>" + html.escape(k) + "</td><td>" + html.escape(str(v)) + "</td></tr>"
    out += "</table><h3>Draft reply</h3><div class='reply'>" + html.escape(s.get("draft_reply", "")) + "</div>"
    return out


@app.route(route="approval", methods=["GET", "POST"], auth_level=func.AuthLevel.ANONYMOUS)
def approval_page(req: func.HttpRequest) -> func.HttpResponse:
    if req.method == "GET":
        case_id = req.params.get("case", "")
        token = req.params.get("token", "")
        decision = req.params.get("decision", "approve")
    else:
        case_id = req.form.get("case", "")
        token = req.form.get("token", "")
        decision = req.form.get("decision", "")

    rec = _load(case_id)
    if rec is None or not token or token != rec.get("token"):
        return _page("Not found", "<h2>Link not valid</h2><p>This approval link is unknown or has expired.</p>")

    # One-time: once decided, the link only shows the decision
    if rec["status"] != "Pending":
        return _page("Already decided", "<h2>Case " + html.escape(case_id) + " is already " + html.escape(rec["status"]) + "</h2>"
                     "<p>By " + html.escape(rec.get("approver", "")) + " at " + html.escape(rec.get("decided_at", "")) + "</p>"
                     "<p>Comment: " + html.escape(rec.get("comment", "")) + "</p>")

    if req.method == "GET":
        approve_checked = "checked" if decision != "reject" else ""
        reject_checked = "checked" if decision == "reject" else ""
        form = (
            "<h2>Approval request - case " + html.escape(case_id) + "</h2>" + _case_table(rec) +
            "<h3>Your decision</h3><form method='post'>"
            "<input type='hidden' name='case' value='" + html.escape(case_id) + "'>"
            "<input type='hidden' name='token' value='" + html.escape(token) + "'>"
            "<label><input type='radio' name='decision' value='approve' " + approve_checked + "> Approve</label> &nbsp; "
            "<label><input type='radio' name='decision' value='reject' " + reject_checked + "> Reject</label>"
            "<p>Comment (required when rejecting):<br><textarea name='comment' rows='3'></textarea></p>"
            "<p>Your name:<br><input type='text' name='approver' required></p>"
            "<button type='submit'>Submit decision</button></form>"
        )
        return _page("Approve case " + case_id, form)

    # POST: record the decision
    comment = req.form.get("comment", "").strip()
    approver = req.form.get("approver", "").strip()
    if decision not in ("approve", "reject") or not approver:
        return _page("Missing information", "<h2>Please choose a decision and enter your name.</h2>")
    if decision == "reject" and not comment:
        return _page("Comment required", "<h2>A comment is required when rejecting.</h2><p>Go back and add a reason.</p>")

    rec["status"] = "Approved" if decision == "approve" else "Rejected"
    rec["comment"] = comment
    rec["approver"] = approver
    rec["decided_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _approvals().get_blob_client(case_id + ".json").upload_blob(json.dumps(rec), overwrite=True)

    return _page("Decision recorded", "<h2>Case " + html.escape(case_id) + ": " + html.escape(rec["status"]) + "</h2>"
                 "<p>Thank you, " + html.escape(approver) + ". Your decision has been recorded.</p>")
