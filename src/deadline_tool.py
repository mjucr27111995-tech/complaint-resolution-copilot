"""
Deadline tool (Part C) - minimum version.

Plain Python, no AI. Given the rule, the date the customer reported the
error to the bank, and whether the account is new, it returns the due date
and shows its working.

Rules (minimum version):
  Reg E  12 CFR 1005.11(c)(1)      investigate within 10 business days
         12 CFR 1005.11(c)(3)(i)   20 business days if the account is new
  Reg Z  12 CFR 1026.13(c)(1)      acknowledge within 30 days (calendar days).
         Assumption: if day 30 is a weekend or holiday, move to the next
         business day.

Business day = not Saturday, not Sunday, not a US federal holiday (OPM list in
data/federal_holidays.csv).

Not in the minimum version yet: Reg E 45/90-day final deadline,
Reg Z two-billing-cycle resolution deadline.
"""

import csv
import os
from datetime import date, timedelta

REG_E_URL = "https://www.ecfr.gov/current/title-12/chapter-X/part-1005/subpart-A/section-1005.11"
REG_Z_URL = "https://www.ecfr.gov/current/title-12/chapter-X/part-1026/subpart-B/section-1026.13"

# Look next to this file first (inside the MCP server package), then in data/ (in the repo)
_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.exists(os.path.join(_HERE, "federal_holidays.csv")):
    HOLIDAYS_FILE = os.path.join(_HERE, "federal_holidays.csv")
else:
    HOLIDAYS_FILE = os.path.join(_HERE, "..", "data", "federal_holidays.csv")


def load_holidays():
    """Read the OPM holiday list into a dict: date -> holiday name."""
    holidays = {}
    with open(HOLIDAYS_FILE, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            holidays[date.fromisoformat(row["date"])] = row["name"]
    return holidays


HOLIDAYS = load_holidays()


def is_weekend(day):
    return day.weekday() >= 5  # 5 = Saturday, 6 = Sunday


def is_business_day(day):
    return not is_weekend(day) and day not in HOLIDAYS


def calculate_deadline(rule, error_reported_date, new_account):
    """
    rule:        "Reg E" or "Reg Z"
    error_reported_date:  date the customer told the bank (date or "YYYY-MM-DD")
    new_account: True / False (only used by Reg E)

    Returns a dict with the due date and the working.
    """
    if isinstance(error_reported_date, str):
        error_reported_date = date.fromisoformat(error_reported_date)

    weekends_skipped = []
    holidays_skipped = []

    if rule == "Reg E":
        # Step 1: how many business days
        if new_account:
            days_allowed = 20
            paragraph = "12 CFR 1005.11(c)(3)(i)"
        else:
            days_allowed = 10
            paragraph = "12 CFR 1005.11(c)(1)"

        # Step 2: count forward one day at a time, only counting business days.
        # The day the error was reported is day 0 (not counted).
        day = error_reported_date
        counted = 0
        while counted < days_allowed:
            day = day + timedelta(days=1)
            if is_weekend(day):
                weekends_skipped.append(day)
            elif day in HOLIDAYS:
                holidays_skipped.append(day)
            else:
                counted = counted + 1
        due_date = day
        day_type = "business days"
        url = REG_E_URL

    elif rule == "Reg Z":
        # Step 1: 30 calendar days
        days_allowed = 30
        paragraph = "12 CFR 1026.13(c)(1)"
        due_date = error_reported_date + timedelta(days=30)

        # Step 2: if day 30 is not a business day, move to the next one
        while not is_business_day(due_date):
            if is_weekend(due_date):
                weekends_skipped.append(due_date)
            else:
                holidays_skipped.append(due_date)
            due_date = due_date + timedelta(days=1)
        day_type = "calendar days"
        url = REG_Z_URL

    else:
        raise ValueError("Unknown rule: " + str(rule) + ". Use 'Reg E' or 'Reg Z'.")

    result = {
        "rule": rule,
        "paragraph": paragraph,
        # link straight to the paragraph, e.g. ...section-1005.11#p-1005.11(c)(1)
        "url": url + "#p-" + paragraph.replace("12 CFR ", ""),
        "start_date": error_reported_date.isoformat(),
        "new_account": bool(new_account),
        "days_allowed": days_allowed,
        "day_type": day_type,
        "weekend_days_skipped": [d.isoformat() for d in weekends_skipped],
        "holidays_skipped": [d.isoformat() + " " + HOLIDAYS[d] for d in holidays_skipped],
        "due_date": due_date.isoformat(),
    }
    return result


def explain(result):
    """Turn the result into a few readable lines (the 'working')."""
    start = date.fromisoformat(result["start_date"])
    due = date.fromisoformat(result["due_date"])
    lines = [
        "Rule:          " + result["rule"] + " " + result["paragraph"],
        "Start date:    " + start.strftime("%a %d %b %Y") + " (error reported to bank, day 0)",
        "Days allowed:  " + str(result["days_allowed"]) + " " + result["day_type"],
        "Weekend days skipped: " + str(len(result["weekend_days_skipped"])),
        "Holidays skipped:     " + (", ".join(result["holidays_skipped"]) or "none"),
        "Due date:      " + due.strftime("%a %d %b %Y"),
        "Source:        " + result["url"],
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    # Quick demo: the example from the assignment brief (error reported Mon 2 Mar)
    print(explain(calculate_deadline("Reg E", "2026-03-02", new_account=False)))
    print()
    # A case that crosses Presidents' Day (Washington's Birthday, 16 Feb 2026)
    print(explain(calculate_deadline("Reg E", "2026-02-09", new_account=False)))
