"""
Build the 100-row demo dataset from the CFPB Narratives Archive export.

Usage:
    python scripts/build_dataset.py <path to CCDB_Export_16_March_2026.csv>

Output (in data/):
    complaints_100.csv   all 100 rows
    build.csv            70 rows to build and demo with
    eval.csv             30 rows held back for triage evals

Every original CFPB column is kept unchanged. Three synthetic columns are
added, all starting with "synth_" so they are clearly marked as made up.
"""

import csv
import os
import random
import re
import sys
from datetime import date, timedelta

SEED = 42  # fixed seed, so the same 100 rows come out every run

NARRATIVE = "Consumer complaint narrative"
CREDIT_CARD = "Credit card"
CHECKING = "Checking or savings account"
MONEY_TRANSFER = "Money transfer, virtual currency, or money service"

# How many rows per product: (total, how many from "priority" issues, how many held back for eval)
PLAN = {
    CREDIT_CARD:    {"total": 34, "priority": 25, "eval": 10},
    CHECKING:       {"total": 34, "priority": 25, "eval": 10},
    MONEY_TRANSFER: {"total": 32, "priority": 24, "eval": 10},
}

# Issues that are most likely to be a real "error" under Reg E / Reg Z.
# The rest of each product's rows come from other issues, so the demo also
# has cases where no rule fits ("Needs specialist review").
PRIORITY_ISSUES = {
    CREDIT_CARD: [
        "Problem with a purchase shown on your statement",
        "Fees or interest",
        "Problem when making payments",
    ],
    CHECKING: [
        "Managing an account",
        "Problem with a lender or other company charging your account",
    ],
    MONEY_TRANSFER: [
        "Fraud or scam",
        "Unauthorized transactions or other transaction problem",
        "Other transaction problem",
        "Money was not available when promised",
    ],
}

# Keep narratives a readable length for the demo
MIN_CHARS = 200
MAX_CHARS = 2500

SYNTH_COLUMNS = ["synth_error_reported_date", "synth_new_account", "synth_transaction_type"]


# ---------- Step 1: read the source file, keep only rows we can use ----------

def load_candidates(path):
    csv.field_size_limit(10**8)
    candidates = {CREDIT_CARD: [], CHECKING: [], MONEY_TRANSFER: []}
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames
        for row in reader:
            product = row["Product"]
            if product not in candidates:
                continue
            text = row[NARRATIVE].strip()
            if len(text) < MIN_CHARS or len(text) > MAX_CHARS:
                continue
            candidates[product].append(row)
    return columns, candidates


# ---------- Step 2: pick rows per product (priority issues + others) ----------

def pick_rows(rng, product, rows):
    plan = PLAN[product]
    priority = []
    other = []
    for row in rows:
        if row["Issue"] in PRIORITY_ISSUES[product]:
            priority.append(row)
        else:
            other.append(row)

    picked = rng.sample(priority, plan["priority"])
    picked += rng.sample(other, plan["total"] - plan["priority"])
    rng.shuffle(picked)
    return picked


# ---------- Step 3: add the 3 synthetic columns ----------

def guess_transaction_type(rng, product, text):
    """Synthetic. Uses simple keywords from the narrative so the value
    usually fits the story; falls back to a random choice."""
    if product == CREDIT_CARD:
        return "credit_card_purchase"

    t = text.lower()
    # \b = whole word only, so "treatment" does not count as "atm"
    if re.search(r"\batms?\b", t):
        return "atm_withdrawal"
    if "international" in t or "overseas" in t or "abroad" in t:
        return "international_transfer"
    if "zelle" in t or "venmo" in t or "cash app" in t or "paypal" in t:
        return "p2p_transfer"
    if "debit card" in t:
        return "pos_debit"

    if product == CHECKING:
        return rng.choice(["pos_debit", "ach_debit", "online_transfer", "atm_withdrawal"])
    return rng.choice(["p2p_transfer", "online_transfer", "international_transfer"])


def add_synthetic(rng, row):
    received = date.fromisoformat(row["Date received"][:10])

    # Customer told the bank 3 to 30 days before they complained to the CFPB
    days_before = rng.randint(3, 30)
    row["synth_error_reported_date"] = (received - timedelta(days=days_before)).isoformat()

    # About 15% of accounts are new (opened in the last 30 days)
    row["synth_new_account"] = "True" if rng.random() < 0.15 else "False"

    row["synth_transaction_type"] = guess_transaction_type(rng, row["Product"], row[NARRATIVE])
    return row


# ---------- Step 4: write the files ----------

def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/build_dataset.py <source csv>")
        sys.exit(1)

    rng = random.Random(SEED)
    columns, candidates = load_candidates(sys.argv[1])
    out_columns = columns + SYNTH_COLUMNS

    all_rows = []
    build_rows = []
    eval_rows = []
    for product in [CREDIT_CARD, CHECKING, MONEY_TRANSFER]:
        picked = pick_rows(rng, product, candidates[product])
        for row in picked:
            add_synthetic(rng, row)
        n_eval = PLAN[product]["eval"]
        eval_rows += picked[:n_eval]
        build_rows += picked[n_eval:]
        all_rows += picked

    data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
    data_dir = os.path.normpath(data_dir)
    write_csv(os.path.join(data_dir, "complaints_100.csv"), out_columns, all_rows)
    write_csv(os.path.join(data_dir, "build.csv"), out_columns, build_rows)
    write_csv(os.path.join(data_dir, "eval.csv"), out_columns, eval_rows)

    print("Wrote", len(all_rows), "rows:", len(build_rows), "build,", len(eval_rows), "eval")
    print("Folder:", data_dir)


if __name__ == "__main__":
    main()
