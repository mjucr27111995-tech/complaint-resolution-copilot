"""
Runner: one complaint in -> one case record out (Section 5 of the brief).

    Triage Agent -> Resolution Agent (search + MCP deadline tool + draft reply) -> case record

Usage (from the project folder):
    # a complaint from data/build.csv or data/eval.csv, by Complaint ID
    .venv\\Scripts\\python src/run_case.py 20825931

    # your own complaint text (e.g. the example from the brief)
    .venv\\Scripts\\python src/run_case.py --text "$400 was taken from my account by a transfer I didn't make. I called the bank and nothing happened." --error-date 2026-03-02 --new-account false

The case record is printed and saved to cases/<complaint id>.json
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from tracing import current_trace_id, flush, setup_tracing, tracer  # noqa: E402

setup_tracing()   # before the agents are imported, so their clients are instrumented

import openai                                       # noqa: E402

from approval import request_approval              # noqa: E402
from audit import write_audit_row                  # noqa: E402
from guardrails import check_prompt_injection, check_reply, is_content_filter_block  # noqa: E402
from resolution_agent import NEEDS_REVIEW, resolve  # noqa: E402
from triage_agent import triage                     # noqa: E402

CASES_DIR = os.path.join(ROOT, "cases")
BLOCKED = "Blocked by guardrail (possible prompt injection)"


def load_complaint(complaint_id):
    for name in ["build.csv", "eval.csv"]:
        with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["Complaint ID"] == complaint_id:
                    return {
                        "complaint_id": complaint_id,
                        "source": "CFPB (data/" + name + ")",
                        "date_received": r["Date received"],
                        "cfpb_product": r["Product"],
                        "cfpb_issue": r["Issue"],
                        "text": r["Consumer complaint narrative"],
                        "synth_error_reported_date": r["synth_error_reported_date"],
                        "synth_new_account": r["synth_new_account"] == "True",
                    }
    raise SystemExit("Complaint ID not found in data/build.csv or data/eval.csv: " + complaint_id)


def case_status(triage_result, resolution):
    """What happens next with the case."""
    if resolution["status"] == NEEDS_REVIEW:
        return NEEDS_REVIEW
    if triage_result["risk"] == "High":
        return "Pending approval"          # step 6: a person must approve or reject
    return "Ready to send (Normal risk, no approval needed)"


def run_case(complaint):
    # The whole case is one trace; "case" is its root span
    with tracer.start_as_current_span("case") as span:
        span.set_attribute("complaint.id", complaint["complaint_id"])
        record = _run_case(complaint)
        span.set_attribute("case.status", record["status"])
        span.set_attribute("case.risk", record["triage"]["risk"])
        span.set_attribute("case.rule", record["rule"]["paragraph"])
        span.set_attribute("case.due_date", record["deadline"]["due_date"])
        return record


def _blocked_record(complaint, trace_id, layer, details):
    """Case record for a complaint stopped by a guardrail - no agent output is used."""
    return {
        "complaint": complaint,
        "triage": {"product": "", "issue": "", "risk": "", "risk_reason": "", "llm_risk": "", "keyword_hits": []},
        "rule": {"regulation": "", "paragraph": "", "url": "", "why_this_rule": "", "citation_verified": None},
        "deadline": {"due_date": "", "due_date_verified": None, "working": None},
        "draft_reply": "",
        "specialist_reason": "Blocked by guardrail: " + layer + ". A person must review this complaint.",
        "resolution_steps": [],
        "guardrail": {"blocked": True, "layer": layer, "details": details},
        "status": BLOCKED,
        "approval": None,
        "meta": {
            "model": "",
            "triage_prompt_version": "",
            "resolution_prompt_version": "",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "trace_id": trace_id,
        },
    }


def _save(record):
    os.makedirs(CASES_DIR, exist_ok=True)
    path = os.path.join(CASES_DIR, record["complaint"]["complaint_id"] + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2, ensure_ascii=False)
    record["_saved_to"] = path
    return record


def _run_case(complaint):
    trace_id = current_trace_id()

    # 0. Guardrail layer 1: Prompt Shields, before any agent sees the complaint
    with tracer.start_as_current_span("guardrail_prompt_shields") as s:
        shield = check_prompt_injection(complaint["text"])
        s.set_attribute("guardrail.attack_detected", shield["attack_detected"])
    if shield["attack_detected"]:
        record = _blocked_record(complaint, trace_id, shield["layer"], shield["raw"])
        write_audit_row(record)
        return _save(record)

    # 1 + 2. Triage Agent, then Resolution Agent
    #        Guardrail layer 2: the model's content filter (jailbreak detection) may stop a call
    try:
        t = triage(complaint["text"])
        r = resolve(complaint["text"], t, complaint["synth_error_reported_date"], complaint["synth_new_account"])
    except openai.BadRequestError as e:
        if not is_content_filter_block(e):
            raise
        record = _blocked_record(complaint, trace_id, "Azure OpenAI content filter (jailbreak detection)", str(e)[:300])
        write_audit_row(record)
        return _save(record)

    # Guardrail layer 3: check the draft reply before it can go anywhere
    reply_problems = check_reply(r["draft_reply"])
    if reply_problems:
        r["status"] = NEEDS_REVIEW
        r["specialist_reason"] = "Draft reply failed the reply check: " + ", ".join(reply_problems)

    # 3. Case record
    record = {
        "complaint": complaint,
        "triage": {
            "product": t["product"],
            "issue": t["issue"],
            "risk": t["risk"],
            "risk_reason": t["risk_reason"],
            "llm_risk": t["llm_risk"],
            "keyword_hits": t["keyword_hits"],
        },
        "rule": {
            "regulation": r["regulation"],
            "paragraph": r["cited_paragraph"],
            "url": r["citation_url"],
            "why_this_rule": r["why_this_rule"],
            "citation_verified": r["citation_verified"],
        },
        "deadline": {
            "due_date": r["due_date"],
            "due_date_verified": r["due_date_verified"],
            "working": r.get("deadline_working"),
        },
        "draft_reply": r["draft_reply"],
        "specialist_reason": r["specialist_reason"],
        "resolution_steps": r["steps"],
        "guardrail": {"blocked": False, "prompt_shields": "no attack detected", "reply_check": reply_problems or "passed"},
        "status": case_status(t, r),
        "approval": None,   # filled in by step 6 for High-risk cases
        "meta": {
            "model": r["model"],
            "triage_prompt_version": t["prompt_version"],
            "resolution_prompt_version": r["prompt_version"],
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "trace_id": trace_id,
        },
    }

    # 4. Approval (Part D): only High-risk cases with a drafted reply
    if record["status"] == "Pending approval":
        with tracer.start_as_current_span("approval_request") as s:
            record["approval"] = request_approval(record)
            s.set_attribute("approval.sent_via", record["approval"]["sent_via"])

    # 5. Audit log (Part E): one row per case
    write_audit_row(record)
    return _save(record)


def print_record(rec):
    c = rec["complaint"]
    line = "-" * 88
    print(line)
    print("CASE RECORD  -  complaint", c["complaint_id"])
    print(line)
    print("Complaint     ", c["text"][:300].replace("\n", " ") + ("..." if len(c["text"]) > 300 else ""))
    print("              error reported (synthetic):", c["synth_error_reported_date"],
          "| new account (synthetic):", "Yes" if c["synth_new_account"] else "No")
    g = rec.get("guardrail") or {}
    if g.get("blocked"):
        print("GUARDRAIL      BLOCKED by", g["layer"])
        print("               details:", json.dumps(g["details"])[:200])
        print("               No agent output was used. A person must review this complaint.")
        print("Status        ", rec["status"])
        print("Trace id      ", rec["meta"].get("trace_id") or "(tracing off)")
        print("Audit row     ", "audit/audit_log.csv")
        print("Saved to      ", rec["_saved_to"])
        print(line)
        return
    print("Triage        product:", rec["triage"]["product"])
    print("              issue:  ", rec["triage"]["issue"])
    print("              risk:   ", rec["triage"]["risk"], "-", rec["triage"]["risk_reason"])
    print("Guardrails    Prompt Shields: no attack detected | reply check:",
          "passed" if g.get("reply_check") == "passed" else g.get("reply_check"))
    if rec["rule"]["paragraph"]:
        print("Rule          ", rec["rule"]["regulation"], rec["rule"]["paragraph"],
              "(verified)" if rec["rule"]["citation_verified"] else "(NOT VERIFIED)")
        print("              ", rec["rule"]["url"])
        w = rec["deadline"]["working"]
        print("Deadline      ", rec["deadline"]["due_date"],
              "(matches calculator)" if rec["deadline"]["due_date_verified"] else "(DOES NOT MATCH CALCULATOR)")
        print("              working: start", w["start_date"], "+", w["days_allowed"], w["day_type"],
              "| weekend days skipped:", len(w["weekend_days_skipped"]),
              "| holidays skipped:", ", ".join(w["holidays_skipped"]) or "none")
        print("Draft reply   " + rec["draft_reply"].replace("\n", "\n              "))
    else:
        print("Rule          none fits -", rec["specialist_reason"])
    print("Status        ", rec["status"])
    if rec.get("approval"):
        print("Approval      ", "approval email sent to the reviewer at", rec["approval"]["requested_at"],
              "- run: .venv\\Scripts\\python src\\check_approval.py", c["complaint_id"])
    m = rec["meta"]
    print("Meta          model", m["model"], "| prompts", m["triage_prompt_version"], "+", m["resolution_prompt_version"], "|", m["created_at"])
    print("Trace id      ", m.get("trace_id") or "(tracing off)")
    print("Audit row     ", "audit/audit_log.csv")
    print("Saved to      ", rec["_saved_to"])
    print(line)


def main():
    parser = argparse.ArgumentParser(description="Run one complaint through the copilot.")
    parser.add_argument("complaint_id", nargs="?", help="Complaint ID from data/build.csv or data/eval.csv")
    parser.add_argument("--text", help="Your own complaint text instead of a Complaint ID")
    parser.add_argument("--error-date", help="synth_error_reported_date for --text (YYYY-MM-DD)")
    parser.add_argument("--new-account", default="false", help="true/false for --text")
    args = parser.parse_args()

    if args.text:
        if not args.error_date:
            raise SystemExit("--error-date is required with --text")
        complaint = {
            "complaint_id": "manual-" + datetime.now().strftime("%Y%m%d-%H%M%S"),
            "source": "typed in",
            "date_received": None,
            "cfpb_product": None,
            "cfpb_issue": None,
            "text": args.text,
            "synth_error_reported_date": args.error_date,
            "synth_new_account": args.new_account.lower() == "true",
        }
    elif args.complaint_id:
        complaint = load_complaint(args.complaint_id)
    else:
        raise SystemExit("Give a Complaint ID, or --text with --error-date")

    print_record(run_case(complaint))
    flush()   # send the trace to Application Insights before exiting


if __name__ == "__main__":
    main()
