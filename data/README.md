# Data

## Source (D1)

The CFPB stopped publishing complaint narratives in the live Consumer Complaint Database on 14 Aug 2026.
The narratives were taken instead from the CFPB's official **Consumer Complaint Database Narratives Archive**:

- Page: https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/
- File: `CCDB Export March 2026` (complaints received 1–31 Mar 2026)
- Same columns as the live database (D2), including `Consumer complaint narrative`

The raw file (220 MB) is not committed. To rebuild:

```
python scripts/build_dataset.py <path to CCDB_Export_16_March_2026.csv>
```

## Files

| File | Rows | Use |
|---|---|---|
| `complaints_100.csv` | 100 | All selected rows |
| `build.csv` | 70 | Build and demo |
| `eval.csv` | 30 | Held back for triage evals (Part F) |

Split by product: Credit card 24/10, Checking or savings 24/10, Money transfer 22/10 (build/eval). No complaint is in both files.

## How the rows were picked

- Products: Credit card; Checking or savings account; Money transfer, virtual currency, or money service
- Narrative is 200–2,500 characters long
- About 75% from issues likely to be a Reg E or Reg Z error (e.g. "Problem with a purchase shown on your statement", "Fraud or scam", "Unauthorized transactions"), and 25% from other issues, to test "Needs specialist review"
- Fixed random seed (42), so the same rows come out every run

## Columns

All 16 original CFPB columns are kept unchanged. Three **synthetic** columns are added. Anything starting with `synth_` is **made up**, not CFPB data.

| Column | Values | How it was made | Why the deadline needs it |
|---|---|---|---|
| `synth_error_reported_date` | date | `Date received` minus a random 3–30 days. Customers usually contact the bank first and escalate to the CFPB 2–4 weeks later. | Day 0 of the deadline clock is when the customer told the bank, not when the CFPB received the complaint |
| `synth_new_account` | True / False | Random, about 15% True | Reg E: 10 business days normally, 20 for a new account |
| `synth_transaction_type` | `credit_card_purchase`, `pos_debit`, `atm_withdrawal`, `ach_debit`, `online_transfer`, `p2p_transfer`, `international_transfer` | Credit card rows are always `credit_card_purchase`. Others use keywords in the narrative (e.g. "ATM", "Zelle", "international", "debit card"), otherwise random | Reg E: up to 45 days normally, 90 for point-of-sale or international |

In a real bank these three values would come from the bank's own systems (call logs, account records, transaction data), not be generated.

Narratives were already masked by the CFPB (`XX/XX/2025`, `XXXX`).
