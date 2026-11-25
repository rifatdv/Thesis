"""Independent re-verification of every cited reference (review item 14).
Journal/book DOIs -> Crossref API (title similarity, year, container); arXiv ids -> arXiv API; web sources -> the saved
evidence file must exist. Output: thesis/reference_verification.csv"""
import csv
import difflib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
order = json.load(open(ROOT / "thesis" / "build" / "citation_order.json"))["order"]
web = json.load(open(ROOT / "research" / "literature" / "web_sources.json", encoding="utf-8"))
UA = {"User-Agent": "SolarIntelligence-thesis-reference-check/1.0"}


def norm(s):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"<[^>]+>", "", (s or "").lower()))


def get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            last = e; time.sleep(2 + 3 * k)
    return f"ERROR {last}"


rows = []
for i, k in enumerate(order, 1):
    if k in web:
        w = web[k]; ev = w.get("evidence", "")
        files = [e.strip() for e in re.split(r"[;,]", ev) if e.strip()]
        ok = ev.startswith("pvlib.") or (bool(files) and all((ROOT / f).exists() or (ROOT / "datasets" / "raw" / "documents" / Path(f).name).exists() for f in files))
        rows.append({"n": i, "key": k, "type": "web", "check": "evidence file", "result": "OK" if ok else "MISSING EVIDENCE", "detail": ev}); continue
    r = json.load(open(ROOT / "research" / "literature" / "sources" / f"{k}.json", encoding="utf-8"))
    if r.get("arxiv"):
        import subprocess
        x = subprocess.run(["curl", "-s", "-m", "40", "-A", UA["User-Agent"], f"https://export.arxiv.org/api/query?id_list={r['arxiv']}"],
                           capture_output=True, text=True).stdout; time.sleep(3)
        t = re.search(r"<entry>.*?<title>(.*?)</title>", x, re.S)
        t = re.match(r"(.*)", re.sub(r"\s+", " ", t.group(1))) if t else None
        sim = difflib.SequenceMatcher(None, norm(t.group(1) if t else ""), norm(r["title"])).ratio()
        rows.append({"n": i, "key": k, "type": "arXiv", "check": f"arXiv:{r['arxiv']}", "result": "OK" if sim > 0.9 else f"TITLE MISMATCH {sim:.2f}", "detail": (t.group(1) if t else "")[:90]})
    elif r.get("doi"):
        x = get("https://api.crossref.org/works/" + urllib.parse.quote(r["doi"]))
        try:
            m = json.loads(x)["message"]
            ct = (m.get("title") or [""])[0]; yr = str((m.get("issued", {}).get("date-parts") or [[None]])[0][0])
            sim = difflib.SequenceMatcher(None, norm(ct), norm(r["title"])).ratio()
            ok = sim > 0.9 and yr == str(r.get("year"))
            rows.append({"n": i, "key": k, "type": "DOI", "check": r["doi"], "result": "OK" if ok else f"MISMATCH title {sim:.2f} year {yr} vs {r.get('year')}", "detail": ct[:90]})
        except Exception as e:  # noqa: BLE001
            rows.append({"n": i, "key": k, "type": "DOI", "check": r["doi"], "result": f"LOOKUP FAILED {str(x)[:60]}", "detail": ""})
        time.sleep(0.4)
    else:
        rows.append({"n": i, "key": k, "type": "other", "check": "-", "result": "NO IDENTIFIER", "detail": r.get("title", "")[:90]})
with open(ROOT / "thesis" / "reference_verification.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
bad = [r for r in rows if r["result"] != "OK"]
print(f"{len(rows)} references checked; {len(rows) - len(bad)} OK")
for b in bad:
    print(b)
