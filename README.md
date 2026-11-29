# Complaint Resolution Copilot — Agentic AI on the Microsoft stack

A copilot for **bank staff** handling customer complaints about credit cards, bank accounts and money transfers.

**A complaint goes in → a case comes out:** classification, the US rule that applies (Reg E / Reg Z) with a link to the paragraph, a calculated deadline with its working, a cited draft reply, an approval decision for High-risk cases, a trace and an audit row.

**Design note:** [docs/DESIGN_NOTE.md](docs/DESIGN_NOTE.md) (Word version: `docs/Design_Note_Complaint_Copilot.docx`) · **Eval results:** [evals/RESULTS.md](evals/RESULTS.md)

![Architecture](docs/images/architecture.png)

![Four scenarios](docs/images/scenarios.png)

The same flow as text:

```
complaint
   │
   ▼
Guardrail: Prompt Shields ──attack──► case "Blocked by guardrail"
   │
   ▼
Triage Agent (Foundry)          product + issue from the CFPB menu, risk High/Normal
   │                            (LLM rules + keyword safety net, config/risk_rules.json)
   ▼
product → Reg E / Reg Z         config/product_rule_map.json (plain code)
   │
   ▼
Resolution Agent (Foundry)
   ├── search_regulations ────► Azure AI Search, hybrid (BM25 + vectors), 40 paragraphs
   ├── calculate_deadline ────► MCP tool on Azure Functions (weekends + federal holidays)
   └── draft reply citing the paragraph, or "Needs specialist review"
   │
   ▼
code checks                     citation came from search/tool · due date = tested calculator
reply check                     no refund promises / admissions of fault
   │
   ├── Normal risk ──► "Ready to send"
   └── High risk ───► Logic App ──► email (Azure Communication Services) ──► reviewer
                                     approval page: Approve / Reject + comment
   │
   ▼
case file (cases/) · audit row (audit/audit_log.csv) · trace (Application Insights)
```

## What the web page looks like

Basic Streamlit front end (`src/app.py`), three tabs. Screenshots are from real demo runs.

**1. Run a complaint**: pick one from the CFPB data or type your own, plus the (synthetic) date the customer reported the error and the new-account flag.

![Run a complaint](docs/images/ui_1_run_form.png)

**After clicking Run** (the brief's example): the case appears below the form: product, issue, risk High, Reg E §1005.11(c)(1) with link, due **Mon 16 Mar 2026** with its working (4 weekend days skipped), the cited draft reply, and "Pending approval" (the approval email has been sent; "Check approval" picks up the reviewer's decision). The trace ID at the bottom opens the trace in Application Insights.

![After clicking Run](docs/images/ui_1b_run_result.png)

**2. Ask the regulations**: the brief's test question returns the paragraphs with ID and link (hybrid search; §1005.11(c)(1) is the 10-business-day rule).

![Ask the regulations](docs/images/ui_2_ask_regulations.png)

**3. A High-risk case, rejected by the reviewer with a comment**: classification, verified rule with link, deadline with its working, cited draft reply, approval decision. The audit log is at the top of the tab.

![High-risk case rejected with comment](docs/images/ui_3_case_rejected.png)

**4. No rule fits**: closing an account is not an "error" under Reg E or Reg Z, so the copilot returns "Needs specialist review" instead of guessing.

![Needs specialist review](docs/images/ui_4_case_specialist.png)

**5. Prompt injection blocked**: Prompt Shields flags the hidden instructions before any agent runs.

![Blocked by guardrail](docs/images/ui_5_case_blocked.png)

## What is in the repo

| Path | What |
|---|---|
| `src/run_case.py` | **Entry point**: one complaint → one case record (console) |
| `src/app.py` | Basic web page (Streamlit): run a complaint, ask the regulations, cases & audit log |
| `src/triage_agent.py` | Triage Agent (Azure AI Foundry prompt agent, JSON-schema output) |
| `src/resolution_agent.py` | Resolution Agent (function tool for search + MCP tool for deadlines) |
| `src/deadline_tool.py` | Deadline calculator — plain Python, no AI |
| `src/kb_search.py`, `src/embeddings.py` | Knowledge-base search (keyword or hybrid) |
| `src/guardrails.py` | Prompt Shields, content-filter handling, reply check |
| `src/approval.py`, `src/check_approval.py` | Approval request and decision |
| `src/tracing.py`, `src/audit.py` | OpenTelemetry → Application Insights; audit log |
| `mcp_server/` | Azure Functions app: MCP tool `calculate_deadline_tool` + approval page |
| `infra/` | ARM templates: Logic App, email service |
| `config/` | CFPB product/issue menu, risk rules, product → regulation map |
| `data/` | 100 CFPB complaints (70 build / 30 eval) with synthetic columns, holidays, regulation chunks — see `data/README.md` |
| `scripts/` | Build the dataset, download/split/index the regulations, deploy and test the MCP server |
| `tests/` | 5 deadline unit tests |
| `evals/` | Triage eval, rules eval (Azure AI Evaluation SDK), guardrail test, **`RESULTS.md`** |
| `cases/`, `audit/` | Example case records and the audit log from demo runs |

## Data

- **D1 complaints:** the CFPB stopped publishing narratives on 14 Aug 2026, so they come from the CFPB **Narratives Archive** (March 2026 export).
- **Synthetic columns** (clearly prefixed `synth_`): `synth_error_reported_date`, `synth_new_account`, `synth_transaction_type`. See `data/README.md`.
- **D3/D4:** Reg E §1005.11 and Reg Z §1026.13 from the eCFR API, split into 40 paragraph chunks with ID and link.
- **D5:** US federal holidays 2026–2027 from OPM.

## Azure resources (one resource group)

| Resource | Used for |
|---|---|
| Azure AI Foundry (AI Services) + project | Two agents; gpt-4.1-mini and text-embedding-3-small; Content Safety (Prompt Shields) |
| Azure AI Search (free) | Index `regulations` with keyword + vector fields |
| Azure Functions (Flex Consumption, Python 3.13) | MCP server (deadline tool) and the approval page |
| Storage account | Functions storage; approval decisions |
| Logic App + Azure Communication Services Email | Approval emails (send-only; no mailbox access) |
| Application Insights | Traces, connected to the Foundry project |

Secrets are kept out of code: `.env` locally (git-ignored) and a Foundry **project connection** for the MCP key.

## Setup

Requires Python 3.13, Azure CLI (`az login`), and the Azure resources above.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
# create .env with the settings listed in .env.example
```

One-off build steps (already done for the demo):

```powershell
python scripts\build_dataset.py <CFPB archive csv>            # data/build.csv, data/eval.csv
python scripts\download_regulations.py                       # eCFR -> data/regulations/
python scripts\split_regulations.py                          # -> data/regulation_chunks.json
.venv\Scripts\python scripts\index_regulations.py            # -> Azure AI Search (hybrid)
.\scripts\deploy_mcp_server.ps1                              # -> Azure Functions
.venv\Scripts\python src\triage_agent.py                     # create/update agents in Foundry
.venv\Scripts\python src\resolution_agent.py
```

## Run

```powershell
# web page (basic front end)
.venv\Scripts\streamlit run src\app.py

# one complaint from the data
.venv\Scripts\python src\run_case.py 20825931

# your own complaint
.venv\Scripts\python src\run_case.py --text "$400 was taken from my account by a transfer I didn't make." --error-date 2026-03-02 --new-account false

# after the reviewer clicks Approve/Reject in the email
.venv\Scripts\python src\check_approval.py <complaint id>

# ask the knowledge base a question
.venv\Scripts\python src\kb_search.py "How long does the bank have to investigate an account error?"
```

## Tests and evals

```powershell
python -m unittest discover tests -v              # 5 deadline tests
.venv\Scripts\python evals\eval_triage.py         # 30 held-back complaints
.venv\Scripts\python evals\eval_rules.py          # 10 questions, groundedness + relevance
.venv\Scripts\python evals\guardrail_test.py      # prompt-injection test
```

Results: **[evals/RESULTS.md](evals/RESULTS.md)**.
