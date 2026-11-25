"""Cross-check every number in the abstract and Chapters 5-7 against the artefact-derived values
(thesis/facts.json, thesis/tables/*.csv, results/tables/*.csv). Prints numbers that do not appear in any artefact
(after rounding to the precision written), with their context, for manual review. Exit code 0 always; the list is
the review worklist."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
vals = set()


def add(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return
    for x2 in ((x, abs(x)) + ((100 * x, abs(100 * x)) if abs(x) <= 1 else ())):
        vals.add(round(x2, 6))


def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            walk(k); walk(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            walk(v)
    else:
        add(o)
        if isinstance(o, str):
            for t in re.findall(r"-?\d+(?:\.\d+)?", o):
                add(t)


walk(json.load(open(ROOT / "thesis" / "facts.json", encoding="utf-8")))
for f in list((ROOT / "thesis" / "tables").glob("*.csv")):
    for row in csv.reader(open(f, encoding="utf-8", errors="ignore")):
        for c in row:
            for t in re.findall(r"-?\d+(?:\.\d+)?", c):
                add(t)

ALLOW = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 0, 20, 30, 40, 50, 90, 95, 100, 400, 2015, 2016, 2017, 2018, 2019, 2020, 2021,
         2022, 2023, 2024, 2025, 2026, 1.5, 0.05}


def matches(tok):
    x = float(tok)
    if x in ALLOW:
        return True
    dec = len(tok.split(".")[1]) if "." in tok else 0
    return any(round(v, dec) == x for v in vals if abs(v - x) < 1)


bad = 0
for fn in ["00_front.md", "05_results.md", "06_discussion.md", "07_conclusion.md"]:
    text = (ROOT / "thesis" / "chapters" / fn).read_text(encoding="utf-8")
    if fn == "00_front.md":
        text = text[text.index("# Abstract"):text.index("::toc")]
    text = re.sub(r"\{#[^}]+\}|@\w+:[\w-]+|\[@[^\]]+\]|tables/\S+|figures/\S+|D-\w+-\d+|D-\d+|Eq\. @eq:\w+", " ", text)
    for m in re.finditer(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![\w])", text):
        tok = m.group(1).replace(",", "")
        if not matches(tok):
            bad += 1
            print(f"{fn}: {m.group(1):>10}  …{text[max(0, m.start() - 60):m.end() + 30].replace(chr(10), ' ')}…")
print("unmatched numbers:", bad)
