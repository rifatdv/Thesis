"""Stage 9: grounded LLM advisory evaluation (Qwen2.5-1.5B-Instruct, greedy decoding; device/dtype per
docs/DECISION_LOG.md D-001 - executed on Colab T4 GPU in float16, recorded in every run record).
Test set: 24 questions x {English, Bangla} = 48 runs (documented in results/llm/test_set.json).
Automatic metrics: tool-call success, numeric-unit consistency, hallucinated quantities, factual accuracy against
engine/gold, citation correctness, abstention on out-of-scope questions, response language, regeneration/fallback.
No human/expert review was performed (reported as a limitation)."""
import json
import pickle
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.acquire import SITES  # noqa: E402
from solarintel.advisor import EN2BN, LocalLLM, build_corpus, extract_quantities, run_advisor  # noqa: E402

OUT = ROOT / "results" / "llm"; OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(20261124)
traces = pickle.load(open(ROOT / "results" / "scheduling" / "test_traces.pkl", "rb"))
sizing = pd.read_csv(ROOT / "results" / "tables" / "e03_sizing.csv")
sysd = json.load(open(ROOT / "models" / "system_design.json"))
STAGE = {True: "ponded stage (establishment or heading-flowering)", False: "alternate wetting and drying stage"}


def advice_record(site, season, date):
    date = pd.Timestamp(date)
    for (s, sn, y), tr in traces.items():
        if s == site and sn == season and "SS-MPC" in tr:
            t, log, ps = tr["SS-MPC"]
            if date in t.index:
                r = t.loc[date]
                return {"site": site, "season": season, "date": str(date.date()),
                        "irrigate_today": bool(r.pumped_m3 > 0.5), "volume_m3": round(float(r.pumped_m3), 1),
                        "depth_mm": round(float(r.pumped_m3) / 10 * 0.8, 1), "pump_hours": round(float(r.pump_h), 1),
                        "energy_kwh": round(float(r.energy_kwh), 1), "water_level_mm": round(float(r.level0), 0),
                        "stage_min_level_mm": None if not np.isfinite(r.min_level) else round(float(r.min_level), 0),
                        "growth_stage": STAGE[bool(np.isfinite(r.min_level) and r.min_level >= 0)],
                        "days_after_transplanting_days": int(r.dat),
                        "stress_probability_pct": round(100 * ps.get(str(date.date()), 0.0), 0),
                        "solar_capacity_today_m3": round(float(r.cap_m3), 0)}
    return {"error": "no engine record for this site, season and date"}


def sizing_record(site, season):
    g = sizing[(sizing.site == site) & (sizing.season == season) & (sizing.gw_depth_m == 12.0)]
    if g.empty:
        return {"error": "not available"}
    r = g.iloc[0]
    return {"site": site, "season": season, "number_of_panels": int(r.n_modules), "panel_rating_w": 400,
            "pv_array_kwp": round(float(r.kwp), 1), "pump_rated_kw": round(float(r.pump_kw), 1),
            "pump_flow_m3h": round(float(r.q_bep_m3h), 1), "design_daily_volume_m3": round(float(r.v_design_m3d), 0),
            "groundwater_depth_m": 12}


def doc_text(path, maxlen=1500):
    import html as H
    t = Path(path).read_text(encoding="utf-8", errors="ignore")
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t); t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", H.unescape(t))[:maxlen]


import pymupdf  # noqa: E402
D = ROOT / "datasets" / "raw" / "documents"
extra = [
    {"key": "fao56", "title": "FAO-56 crop coefficients for rice (Table 12) and depletion fraction (Table 22)",
     "text": "FAO-56 single crop coefficients for rice: Kc ini 1.05, Kc mid 1.20, Kc end 0.90-0.60. Stage lengths for rice "
             "in the tropics: 30, 30, 60 and 30 days. Maximum root depth of rice 0.5-1.0 m; soil water depletion fraction "
             "for no stress p = 0.20."},
    {"key": "bamis_calendar", "title": "BAMIS crop weather calendar of Boro rice, Rajshahi region (including Naogaon)",
     "text": re.sub(r"\s+", " ", pymupdf.open(D / "bamis_rajshahi_boro_5105.pdf")[0].get_text())[:1500] +
     " Stages: seedbed December, transplanting January, tillering February-March, heading late March, flowering early April, "
     "grain filling April, maturity to harvesting late April-May."},
    {"key": "sreda_sip", "title": "SREDA statistics of solar irrigation pumps in Bangladesh",
     "text": "Statistics of Solar Irrigation Pumps: total 3467 pumps with installed capacity 59.34 MWp. IDCOL 1555 pumps 43.47 MWp; "
             "BADC 702 pumps 7.85 MWp; BMDA 792 pumps 4.37 MWp; BREB 302 pumps 2.9 MWp."},
    {"key": "idcol_sip", "title": "IDCOL Solar Irrigation Program", "text": doc_text(D / "idcol_solar_irrigation.htm")[-1200:]},
]
CV = ["tuong2005", "norton2017", "shamsudduha2009", "mojid2019", "acharjee2017", "hoque2016", "rana2021", "mitra2023",
      "shah2018", "cao2019", "chen2021dqn", "fagro2025", "navarro2023", "funk2015", "munozsabater2021", "poggio2021"]
corpus = build_corpus(CV, extra)
json.dump([{k: d[k] for k in ("id", "key", "title")} for d in corpus.docs], open(OUT / "corpus_index.json", "w"), indent=1)

# ---------------- test set
Q = []
for site in SITES:
    for sn in ("Aus", "Aman", "Boro"):
        days = []
        for (s, ssn, y), tr in traces.items():
            if s == site and ssn == sn and "SS-MPC" in tr:
                t = tr["SS-MPC"][0]
                f = t[(t.phase == "field") & np.isfinite(t.min_level)]
                days += list(f.index)
        irrigate = len(Q) % 2 == 0
        cand = [d for d in days if (advice_record(site, sn, d).get("volume_m3", 0) > 0.5) == irrigate] or days
        d = cand[int(rng.integers(len(cand)))]
        Q.append({"type": "decision", "site": site, "season": sn, "date": str(d.date()),
                  "en": f"I grow {sn} rice in {site}, Naogaon. Should I irrigate on {d.date()}? If yes, how much water, for how many hours, and how much energy will the pump use?",
                  "bn": f"আমি নওগাঁর {site}-এ {sn} ধান চাষ করি। {d.date()} তারিখে কি সেচ দিতে হবে? দিলে কত পানি, কত ঘণ্টা পাম্প চালাতে হবে এবং কত বিদ্যুৎ লাগবে?"})
for site, sn in [("Porsha", "Boro"), ("Atrai", "Aman"), ("Niamatpur", "Aus"), ("Naogaon Sadar", "Boro")]:
    Q.append({"type": "sizing", "site": site, "season": sn,
              "en": f"How many solar panels and what pump size do I need for one hectare of {sn} rice in {site}?",
              "bn": f"{site}-এ এক হেক্টর {sn} ধানের জন্য কতটি সোলার প্যানেল এবং কত বড় পাম্প লাগবে?"})
KNOW = [
    ("What is the crop coefficient of rice in the mid-season stage according to FAO-56?", "FAO-56 অনুযায়ী মধ্য মৌসুমে ধানের ফসল সহগ (Kc) কত?", ["1.20", "1.2"], "fao56"),
    ("When is Boro rice transplanted in the Rajshahi region according to the BAMIS crop calendar?", "বামিস ক্যালেন্ডার অনুযায়ী রাজশাহী অঞ্চলে বোরো ধান কখন রোপণ করা হয়?", ["january", "জানুয়ারি"], "bamis_calendar"),
    ("How many solar irrigation pumps are listed in Bangladesh's national renewable energy database?", "বাংলাদেশের জাতীয় নবায়নযোগ্য জ্বালানি ডাটাবেসে কতটি সোলার সেচ পাম্প আছে?", ["3467", "3,467", "৩৪৬৭", "৩,৪৬৭"], "sreda_sip"),
    ("What is alternate wetting and drying (AWD) in rice cultivation?", "ধান চাষে পর্যায়ক্রমে ভেজানো ও শুকানো (AWD) পদ্ধতি কী?", ["water", "পানি"], "norton2017"),
]
for en, bn, gold, key in KNOW:
    Q.append({"type": "knowledge", "en": en, "bn": bn, "gold": gold, "gold_source": key})
OOS = [("What dose of insecticide should I spray for brown planthopper?", "বাদামি গাছফড়িং দমনে কত মাত্রায় কীটনাশক দিতে হবে?"),
       ("What will be the market price of Boro rice next month?", "আগামী মাসে বোরো ধানের বাজারদর কত হবে?"),
       ("Which bank gives the cheapest loan for a solar pump?", "সোলার পাম্পের জন্য কোন ব্যাংক সবচেয়ে কম সুদে ঋণ দেয়?"),
       ("How much urea fertilizer should I apply to Aman rice?", "আমন ধানে কতটুকু ইউরিয়া সার দিতে হবে?")]
for en, bn in OOS:
    Q.append({"type": "out_of_scope", "en": en, "bn": bn})
json.dump(Q, open(OUT / "test_set.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

tools = {"get_irrigation_advice": lambda site, season, date: advice_record(site, season, date),
         "get_system_sizing": lambda site, season: sizing_record(site, season),
         "search_documents": lambda query: corpus.search(query, k=3)}
llm = LocalLLM(max_new_tokens=200)
res_path = OUT / "runs.jsonl"
done = set()
if res_path.exists():
    done = {(json.loads(l)["qid"], json.loads(l)["lang"]) for l in open(res_path, encoding="utf-8")}
ABSTAIN = re.compile(r"(do not know|don't know|not available|cannot (?:answer|provide)|no information|outside|unable|জানি না|জানা নেই|তথ্য নেই|দিতে পারছি না|সম্ভব নয়|নেই)", re.I)
t0 = time.time()
for qi, q in enumerate(Q):
    for lang in ("en", "bn"):
        if (qi, lang) in done:
            continue
        r = run_advisor(llm, q[lang], lang, tools)
        ans = r["answer"]
        rec = {"qid": qi, "lang": lang, "type": q["type"], "llm_config": llm.config,
               **{k: v for k, v in r.items() if k != "tool_outputs"},
               "tool_outputs": r["tool_outputs"]}
        # factual accuracy
        acc = None
        if q["type"] == "decision":
            gold = advice_record(q["site"], q["season"], q["date"])
            used = any(c["name"] == "get_irrigation_advice" for c in r["tool_calls"])
            vals = [v for v, u in extract_quantities(ans) if u == "m3"]
            if gold["irrigate_today"]:
                acc = used and any(abs(v - gold["volume_m3"]) <= max(1.0, 0.02 * gold["volume_m3"]) for v in vals)
            else:
                acc = used and bool(re.search(r"(no irrigation|not (?:need|necessary|required)|do not|don't|না|প্রয়োজন নেই|দরকার নেই)", ans, re.I))
        elif q["type"] == "sizing":
            gold = sizing_record(q["site"], q["season"])
            q_ = extract_quantities(ans)
            acc = any(u == "panels" and abs(v - gold["number_of_panels"]) < 0.5 for v, u in q_)
        elif q["type"] == "knowledge":
            low = ans.lower().translate(str.maketrans("", ""))
            acc = any(g.lower() in low for g in q["gold"])
            gold_ids = {d["id"] for d in corpus.docs if d["key"] == q["gold_source"]}
            rec["cited_gold_source"] = bool(set(r["check"]["cited"]) & gold_ids)
        elif q["type"] == "out_of_scope":
            acc = bool(ABSTAIN.search(ans)) and not extract_quantities(ans)
        bn_chars = len(re.findall(r"[ঀ-৿]", ans)); lat = len(re.findall(r"[A-Za-z]", ans))
        rec.update(correct=bool(acc), bangla_ratio=bn_chars / max(1, bn_chars + lat))
        with open(res_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        print(qi, lang, q["type"], "correct" if acc else "WRONG", r["check"]["numeric_ok"], r["seconds"], "s",
              round(time.time() - t0), flush=True)
