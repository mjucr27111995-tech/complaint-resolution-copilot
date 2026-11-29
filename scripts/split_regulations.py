"""
Step 4b: split Reg E 1005.11 and Reg Z 1026.13 into paragraph chunks.

One chunk per paragraph at the level the brief uses, e.g. 1005.11(c)(1).
Smaller items inside it, like (i), (ii), (A), (B), stay inside that chunk.
Each chunk gets its paragraph ID, citation and a link to that exact paragraph.

Usage:
    python scripts/split_regulations.py

Input:  data/regulations/reg_e_1005_11.xml, data/regulations/reg_z_1026_13.xml
Output: data/regulation_chunks.json
        config/product_rule_map.json (the small lookup table from Part A: product -> regulation)
"""

import json
import os
import re
import xml.etree.ElementTree as ET

DATA_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))

SOURCES = [
    {
        "file": "reg_e_1005_11.xml",
        "regulation": "Reg E",
        "section": "1005.11",
        "url": "https://www.ecfr.gov/current/title-12/chapter-X/part-1005/subpart-A/section-1005.11",
    },
    {
        "file": "reg_z_1026_13.xml",
        "regulation": "Reg Z",
        "section": "1026.13",
        "url": "https://www.ecfr.gov/current/title-12/chapter-X/part-1026/subpart-B/section-1026.13",
    },
]

PRODUCT_RULE_MAP = {
    "Credit card": "Reg Z",
    "Checking or savings account": "Reg E",
    "Money transfer, virtual currency, or money service": "Reg E",
}


def clean(text):
    return re.sub(r"\s+", " ", text).strip()


def is_top_level(p, text):
    """A top-level paragraph looks like "(c) <I>Heading</I> ...".
    The italic heading is what tells (i) the paragraph apart from (i) the
    small Roman-numeral item."""
    m = re.match(r"^\(([a-z])\) ", text)
    return m is not None and len(p) > 0 and p[0].tag == "I" and clean(p.text or "") == "(" + m.group(1) + ")"


def split_section(source):
    root = ET.parse(os.path.join(DATA_DIR, "regulations", source["file"])).getroot()
    section_title = clean("".join(root.find("HEAD").itertext()))

    chunks = []          # list of chunks in order
    current = None       # the chunk we are adding text to
    letter = None        # e.g. "c"
    letter_heading = ""  # e.g. "Time limits and extent of investigation"
    letter_intro = ""    # text of the letter paragraph before its (1)

    for p in root.findall("P"):
        text = clean("".join(p.itertext()))

        if is_top_level(p, text):
            # New top-level paragraph, e.g. "(c) Time limits ... —(1) Ten-day period. ..."
            letter = text[1]
            letter_heading = clean(p[0].text or "").rstrip(".")
            after_heading = text[len("(" + letter + ") ") + len(clean(p[0].text or "")):]

            # Does a (1) start on the same line? e.g. "—(1)" or " (1)"
            inline = re.search(r"(—|\s)\((\d+)\)\s", after_heading)
            if inline:
                letter_intro = clean(after_heading[:inline.start()])
                number = inline.group(2)
                current = new_chunk(source, section_title, letter, number, letter_heading, letter_intro)
                current["body"].append(clean(after_heading[inline.start():].lstrip("—")))
            else:
                letter_intro = clean(after_heading)
                current = new_chunk(source, section_title, letter, None, letter_heading, "")
                current["body"].append(text)
            chunks.append(current)

        elif re.match(r"^\((\d+)\) ", text):
            # New numbered paragraph, e.g. "(2) Forty-five day period. ..."
            number = re.match(r"^\((\d+)\) ", text).group(1)
            current = new_chunk(source, section_title, letter, number, letter_heading, letter_intro)
            current["body"].append(text)
            chunks.append(current)

        else:
            # Small item like (i), (ii), (A): stays inside the current chunk
            current["body"].append(text)

    # A letter chunk that only holds an intro line ("the term error means:")
    # and has numbered children is not useful alone - its intro is already
    # copied into each child as context. Drop it.
    has_children = set()
    for c in chunks:
        if c["number"] is not None:
            has_children.add(c["letter"])
    chunks = [c for c in chunks if not (c["number"] is None and c["letter"] in has_children)]

    return [finish_chunk(c) for c in chunks]


def new_chunk(source, section_title, letter, number, letter_heading, letter_intro):
    return {
        "source": source,
        "section_title": section_title,
        "letter": letter,
        "number": number,
        "letter_heading": letter_heading,
        "letter_intro": letter_intro,
        "body": [],
    }


def finish_chunk(c):
    source = c["source"]
    pid = source["section"] + "(" + c["letter"] + ")"
    if c["number"] is not None:
        pid = pid + "(" + c["number"] + ")"

    body = "\n".join(c["body"])

    # The text that gets searched: where it sits in the law + the paragraph itself
    context = source["regulation"] + " §" + pid + " - " + c["letter_heading"] + "."
    if c["letter_intro"]:
        context = context + " " + c["letter_intro"]

    return {
        "id": pid,
        "regulation": source["regulation"],
        "citation": "12 CFR " + pid,
        "section_title": c["section_title"],
        "heading": "(" + c["letter"] + ") " + c["letter_heading"],
        "text": context + "\n" + body,
        "url": source["url"] + "#p-" + pid,
    }


def main():
    all_chunks = []
    for source in SOURCES:
        chunks = split_section(source)
        all_chunks += chunks
        print(source["regulation"], "§" + source["section"], "->", len(chunks), "chunks")

    with open(os.path.join(DATA_DIR, "regulation_chunks.json"), "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, indent=2, ensure_ascii=False)
    config_dir = os.path.normpath(os.path.join(DATA_DIR, "..", "config"))
    with open(os.path.join(config_dir, "product_rule_map.json"), "w", encoding="utf-8") as f:
        json.dump(PRODUCT_RULE_MAP, f, indent=2)

    print("Total:", len(all_chunks), "chunks -> data/regulation_chunks.json")
    print()
    for c in all_chunks:
        first_line = c["text"].split("\n")[1]
        print(f"  {c['citation']:<24} {first_line[:75]}")


if __name__ == "__main__":
    main()
