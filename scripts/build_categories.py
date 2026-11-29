"""
Build the list of allowed Product and Issue values (the CFPB "menu")
from the CFPB export, for our 3 products.

Usage:
    python scripts/build_categories.py <path to CCDB_Export_16_March_2026.csv>

Output: config/cfpb_categories.json
        { product: [issue, issue, ...], ... }   issues sorted most common first
"""

import collections
import csv
import json
import os
import sys

PRODUCTS = [
    "Credit card",
    "Checking or savings account",
    "Money transfer, virtual currency, or money service",
]

OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "cfpb_categories.json"))


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/build_categories.py <source csv>")
        sys.exit(1)

    csv.field_size_limit(10**8)
    counts = {}
    for p in PRODUCTS:
        counts[p] = collections.Counter()

    with open(sys.argv[1], newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["Product"] in counts:
                counts[row["Product"]][row["Issue"]] += 1

    categories = {}
    for p in PRODUCTS:
        categories[p] = [issue for issue, n in counts[p].most_common()]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(categories, f, indent=2)

    for p in PRODUCTS:
        print(p, "->", len(categories[p]), "issues")
    print("Saved:", OUT)


if __name__ == "__main__":
    main()
