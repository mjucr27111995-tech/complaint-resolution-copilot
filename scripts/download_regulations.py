"""
Step 4a: download Reg E 1005.11 (D3) and Reg Z 1026.13 (D4) from the
official eCFR API and save them as XML in data/regulations/.

Usage:
    python scripts/download_regulations.py
"""

import gzip
import json
import os
import urllib.request

ECFR = "https://www.ecfr.gov/api/versioner/v1"
OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "regulations"))

SECTIONS = [
    {"part": "1005", "section": "1005.11", "file": "reg_e_1005_11.xml"},
    {"part": "1026", "section": "1026.13", "file": "reg_z_1026_13.xml"},
]


def get(url):
    """Download a URL. eCFR requires compressed (gzip) responses."""
    request = urllib.request.Request(url, headers={"Accept-Encoding": "gzip"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
    return data


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    # Step 1: ask eCFR for the latest date Title 12 is up to date as of
    titles = json.loads(get(ECFR + "/titles.json"))
    as_of = None
    for t in titles["titles"]:
        if t["number"] == 12:
            as_of = t["up_to_date_as_of"]
    print("eCFR Title 12 up to date as of:", as_of)

    # Step 2: download each section as XML
    for s in SECTIONS:
        url = ECFR + "/full/" + as_of + "/title-12.xml?part=" + s["part"] + "&section=" + s["section"]
        data = get(url)
        path = os.path.join(OUT_DIR, s["file"])
        with open(path, "wb") as f:
            f.write(data)
        print("Saved", s["section"], "->", path, "(" + str(len(data)) + " bytes)")

    # Step 3: remember which version we downloaded
    with open(os.path.join(OUT_DIR, "version.txt"), "w") as f:
        f.write("eCFR Title 12 as of " + as_of + "\n")


if __name__ == "__main__":
    main()
