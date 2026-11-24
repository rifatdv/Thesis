"""Literature pipeline: verify metadata (Crossref / arXiv) and retrieve abstract text (OpenAlex / arXiv)
so that each source's content can be read before it is cited.

Outputs: research/literature/sources/<key>.json  (metadata + abstract + retrieval log)
         research/literature/source_table.csv
Usage:   python research/literature/lit.py
"""
from __future__ import annotations

import csv
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "sources"
UA = {"User-Agent": "SolarIntelligenceThesis/1.0 (academic literature verification; mailto not provided)"}

# key: ("doi", DOI) | ("search", bibliographic string) | ("arxiv", id)
CANDIDATES = {
    # data and standards
    "funk2015": ("doi", "10.1038/sdata.2015.66"),
    "hersbach2020": ("doi", "10.1002/qj.3803"),
    "munozsabater2021": ("doi", "10.5194/essd-13-4349-2021"),
    "poggio2021": ("doi", "10.5194/soil-7-217-2021"),
    "gelaro2017": ("doi", "10.1175/JCLI-D-16-0758.1"),
    "entekhabi2010": ("doi", "10.1109/JPROC.2010.2043918"),
    "sparks2018": ("doi", "10.21105/joss.01035"),
    "zippenfenig2023": ("doi", "10.5281/zenodo.7970649"),
    "ethiopia2025": ("doi", "10.3389/frwa.2025.1536881"),
    "bdsolar2023": ("doi", "10.1007/s00704-023-04638-3"),
    # rice water management
    "bouman2001": ("doi", "10.1016/S0378-3774(00)00128-1"),
    "tuong2005": ("doi", "10.1626/pps.8.231"),
    "lampayan2015": ("doi", "10.1016/j.fcr.2014.10.013"),
    "norton2017": ("doi", "10.1016/j.fcr.2017.01.016"),
    "acharjee2017": ("doi", "10.1016/j.agwat.2017.09.008"),
    "shahid2011": ("doi", "10.1007/s10584-010-9895-5"),
    "boro_decline": ("search", "Declining trends of water requirements of dry season Boro rice in the north-west Bangladesh"),
    "cao2019": ("search", "Cao Tan paddy rice irrigation scheduling weather forecast Agricultural Water Management 2019 213 714"),
    "chen2021dqn": ("search", "deep Q-network irrigation paddy rice short-term weather forecast Agricultural Water Management 2021 250"),
    "fagro2025": ("doi", "10.3389/fagro.2025.1598811"),
    # groundwater
    "shamsudduha2009": ("doi", "10.5194/hess-13-2373-2009"),
    "rahman2016": ("doi", "10.1007/s40899-016-0057-4"),
    "mojid2019": ("doi", "10.3390/w11061182"),
    # solar irrigation
    "chandel2015": ("doi", "10.1016/j.rser.2015.04.083"),
    "closas2017": ("doi", "10.1016/j.enpol.2017.01.035"),
    "shah2018": ("doi", "10.1088/1748-9326/aae53f"),
    "rana2021": ("doi", "10.1016/j.renene.2020.11.100"),
    "hoque2016": ("doi", "10.14710/ijred.5.1.73-78"),
    "mitra2023": ("doi", "10.1088/1748-9326/ad0eaf"),
    "campana2013": ("doi", "10.1016/j.apenergy.2012.12.073"),
    "navarro2023": ("doi", "10.1007/s10098-023-02486-3"),
    "pardo2024": ("doi", "10.1016/j.renene.2023.119822"),
    "water2024pv": ("doi", "10.3390/w16111493"),
    "mahinda2023": ("doi", "10.1186/s44147-023-00256-y"),
    # PV modelling
    "holmgren2018": ("doi", "10.21105/joss.00884"),
    "anderson2023": ("doi", "10.21105/joss.05994"),
    "erbs1982": ("doi", "10.1016/0038-092X(82)90302-4"),
    "perez1990": ("doi", "10.1016/0038-092X(90)90055-H"),
    "faiman2008": ("doi", "10.1002/pip.813"),
    # forecasting, ML, evaluation
    "yang2018": ("doi", "10.1016/j.solener.2017.11.023"),
    "breiman2001": ("doi", "10.1023/A:1010933404324"),
    "chen2016": ("doi", "10.1145/2939672.2939785"),
    "wrm2024": ("doi", "10.1007/s11269-024-03969-8"),
    "gneiting2007": ("doi", "10.1198/016214506000001437"),
    "bergmeir2012": ("doi", "10.1016/j.ins.2011.12.028"),
    "liakos2018": ("doi", "10.3390/s18082674"),
    "efron1979": ("doi", "10.1214/aos/1176344552"),
    "saxton2006": ("doi", "10.2136/sssaj2005.0117"),
    "kunsch1989": ("doi", "10.1214/aos/1176347265"),
    # scheduling and control
    "wang2009": ("doi", "10.1061/(ASCE)0733-9496(2009)135:5(364)"),
    "mccarthy2013": ("doi", "10.1007/s00271-011-0313-1"),
    "delgoda2016": ("doi", "10.1016/j.envsoft.2015.12.012"),
    "mayne2014": ("doi", "10.1016/j.automatica.2014.10.128"),
    # LLM
    "ji2023": ("doi", "10.1145/3571730"),
    "lewis2020": ("arxiv", "2005.11401"),
    "schick2023": ("arxiv", "2302.04761"),
    "balaguer2024": ("arxiv", "2401.08406"),
    "krishokbondhu2025": ("arxiv", "2510.18355"),
    "qwen2025": ("arxiv", "2412.15115"),
    "jae2026": ("doi", "10.4081/jae.2026.1908"),
}


def _openalex(doi: str) -> dict:
    r = requests.get(f"https://api.openalex.org/works/doi:{doi}", headers=UA, timeout=60)
    if r.status_code != 200:
        return {}
    j = r.json()
    inv = j.get("abstract_inverted_index") or {}
    words = sorted(((p, w) for w, ps in inv.items() for p in ps))
    return {"abstract": " ".join(w for _, w in words), "openalex_id": j.get("id"),
            "cited_by_count": j.get("cited_by_count"), "is_oa": (j.get("open_access") or {}).get("is_oa"),
            "oa_url": (j.get("open_access") or {}).get("oa_url")}


def _crossref(doi: str) -> dict:
    r = requests.get(f"https://api.crossref.org/works/{requests.utils.quote(doi, safe='')}", headers=UA, timeout=60)
    if r.status_code != 200:
        return {"status": f"crossref_http_{r.status_code}"}
    m = r.json()["message"]
    return {"status": "verified", "doi": m.get("DOI"), "title": (m.get("title") or [""])[0],
            "authors": [{"family": a.get("family", a.get("name", "")), "given": a.get("given", "")} for a in m.get("author", [])],
            "year": ((m.get("issued") or {}).get("date-parts") or [[None]])[0][0],
            "container": (m.get("container-title") or [""])[0], "volume": m.get("volume"), "issue": m.get("issue"),
            "pages": m.get("page") or m.get("article-number"), "type": m.get("type"), "publisher": m.get("publisher"),
            "crossref_abstract": re.sub(r"<[^>]+>", " ", m.get("abstract", "") or "").strip()}


def _search(q: str) -> str | None:
    r = requests.get("https://api.crossref.org/works", params={"query.bibliographic": q, "rows": 3}, headers=UA, timeout=60)
    items = r.json()["message"]["items"]
    return items[0]["DOI"] if items else None


def _arxiv(aid: str) -> dict:
    r = requests.get(f"http://export.arxiv.org/api/query?id_list={aid}", timeout=60).text
    e = r.split("<entry>")[1]
    g = lambda t: re.sub(r"\s+", " ", re.search(rf"<{t}>(.*?)</{t}>", e, re.S).group(1)).strip()  # noqa: E731
    return {"status": "verified_arxiv", "arxiv": aid, "title": g("title"), "abstract": g("summary"),
            "year": int(g("published")[:4]), "authors": [{"family": n.split()[-1], "given": " ".join(n.split()[:-1])}
                                                          for n in re.findall(r"<name>(.*?)</name>", e)],
            "container": "arXiv preprint", "type": "preprint"}


def main():
    OUT.mkdir(exist_ok=True)
    rows = []
    for key, (kind, val) in CANDIDATES.items():
        f = OUT / f"{key}.json"
        if f.exists():
            rec = json.loads(f.read_text(encoding="utf-8"))
        else:
            rec = {"key": key, "query": [kind, val], "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            try:
                if kind == "arxiv":
                    rec.update(_arxiv(val))
                else:
                    doi = val if kind == "doi" else _search(val)
                    rec.update(_crossref(doi) if doi else {"status": "not_found"})
                    if rec.get("status") == "verified":
                        rec.update(_openalex(rec["doi"]))
            except Exception as exc:  # noqa: BLE001
                rec["status"] = f"error_{type(exc).__name__}"
            f.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
            time.sleep(0.4)
        ab = rec.get("abstract") or rec.get("crossref_abstract") or ""
        rows.append({"key": key, "status": rec.get("status"), "year": rec.get("year"),
                     "first_author": (rec.get("authors") or [{}])[0].get("family", ""), "title": rec.get("title", ""),
                     "container": rec.get("container", ""), "doi": rec.get("doi", rec.get("arxiv", "")),
                     "abstract_words": len(ab.split())})
        print(f"{rows[-1]['status']:15s} {key:18s} {rows[-1]['year']} {rows[-1]['first_author'][:14]:14s} "
              f"abs={rows[-1]['abstract_words']:4d} {rows[-1]['title'][:70]}")
    with open(HERE / "source_table.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
