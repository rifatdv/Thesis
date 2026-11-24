"""Grounded, bilingual (English/Bangla) explanation layer for scheduler decisions.

Design principles:
  1. The engine decides; this layer only explains. It never changes a quantity or controls a pump.
  2. Every number in an explanation must come from the structured decision record (or a cited source
     statement); `check_numbers` enforces this and flags any unsupported number.
  3. Agronomic statements come only from a curated knowledge base whose entries cite verified references.
  4. `llm_prompt` builds a constrained prompt for an optional LLM backend; any LLM output must pass the
     same checker before display. (No LLM output is evaluated in this thesis -- see Chapter 6.)
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
EN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Curated knowledge base. Keys refer to entries in thesis/references.bib.
KB = [
    {"id": "awd_threshold", "ref": "bouman2007water",
     "en": "Under safe alternate wetting and drying, the field is re-flooded when the perched water level falls "
           "about 15 cm below the soil surface.",
     "bn": "নিরাপদ পর্যায়ক্রমে ভেজানো ও শুকানো (AWD) পদ্ধতিতে মাটির নিচে পানির স্তর প্রায় ১৫ সেমি নেমে গেলে জমিতে আবার সেচ দেওয়া হয়।"},
    {"id": "flowering", "ref": "bouman2007water",
     "en": "Rice is most sensitive to water stress around flowering, so the field is kept ponded in that period.",
     "bn": "ফুল আসার সময় ধান পানির ঘাটতিতে সবচেয়ে সংবেদনশীল, তাই এ সময় জমিতে পানি জমিয়ে রাখা হয়।"},
    {"id": "awd_adoption", "ref": "lampayan2015awd",
     "en": "Alternate wetting and drying has been adopted by farmers in several Asian countries as a water-saving practice.",
     "bn": "পানি সাশ্রয়ী পদ্ধতি হিসেবে এশিয়ার বিভিন্ন দেশে কৃষকেরা AWD গ্রহণ করেছেন।"},
    {"id": "kc_rice", "ref": "allen1998fao56",
     "en": "Crop water use is estimated as a crop coefficient multiplied by reference evapotranspiration (FAO-56).",
     "bn": "ফসলের পানির চাহিদা নির্ণয় করা হয় রেফারেন্স বাষ্পীভবন-প্রস্বেদনকে ফসল সহগ দিয়ে গুণ করে (FAO-56)।"},
    {"id": "groundwater", "ref": "mojid2019water",
     "en": "Groundwater levels in parts of north-west Bangladesh have shown declining trends, so avoiding "
           "unnecessary pumping matters.",
     "bn": "উত্তর-পশ্চিম বাংলাদেশের কিছু এলাকায় ভূগর্ভস্থ পানির স্তর নেমে যাওয়ার প্রবণতা দেখা গেছে, তাই অপ্রয়োজনীয় পাম্পিং এড়ানো জরুরি।"},
    {"id": "solar_pump", "ref": "chandel2015review",
     "en": "A solar pump without batteries delivers water only while the panels receive sunlight; cloudy days reduce "
           "the volume that can be pumped.",
     "bn": "ব্যাটারি ছাড়া সৌর পাম্প কেবল রোদ থাকলে পানি তোলে; মেঘলা দিনে পাম্প করা পানির পরিমাণ কমে যায়।"},
    {"id": "solar_gw_risk", "ref": "closas2017solar",
     "en": "Because solar pumping has near-zero running cost, it can encourage over-extraction of groundwater "
           "unless use is managed.",
     "bn": "সৌর পাম্পের চালানোর খরচ প্রায় শূন্য হওয়ায় ব্যবস্থাপনা না থাকলে ভূগর্ভস্থ পানির অতিরিক্ত উত্তোলনের ঝুঁকি থাকে।"},
]


@dataclass
class Decision:
    date: str
    season: str
    dat: int                 # days after transplanting
    pump_m3: float
    pump_mm: float
    level_mm: float          # storage at start of day (mm, negative = below surface, storage terms)
    threshold_mm: float
    rain_fc_mm: float        # forecast rain next 2 days (mm)
    capacity_fc_m3: float    # forecast pumpable volume tomorrow (m3)
    sensitive: bool
    flags: tuple = ()        # e.g. ("PLANNED_DEFICIT",)
    data_note: str = "NASA POWER gridded data; not a field measurement."


_vec = TfidfVectorizer().fit([k["en"] for k in KB])
_kbm = _vec.transform([k["en"] for k in KB])


def retrieve(query: str, k: int = 2) -> list[dict]:
    s = cosine_similarity(_vec.transform([query]), _kbm).ravel()
    return [KB[i] for i in np.argsort(-s)[:k] if s[i] > 0]


def _fmt(x: float, nd: int = 0) -> str:
    return f"{x:.{nd}f}"


def explain(d: Decision, lang: str = "en") -> dict:
    """Deterministic template explanation. Returns text, the numbers it is allowed to contain, citations."""
    if d.pump_m3 > 0.5:
        action_en = f"Pump about {_fmt(d.pump_m3)} m3 today (about {_fmt(d.pump_mm)} mm over the field)."
        action_bn = f"আজ প্রায় {_fmt(d.pump_m3)} ঘনমিটার পানি পাম্প করুন (জমিতে প্রায় {_fmt(d.pump_mm)} মিমি)।"
    else:
        action_en, action_bn = "No irrigation is needed today.", "আজ সেচের প্রয়োজন নেই।"
    reasons_en, reasons_bn, query = [], [], []
    reasons_en.append(f"Field water storage is {_fmt(d.level_mm)} mm against a minimum of {_fmt(d.threshold_mm)} mm "
                      f"on day {d.dat} after transplanting.")
    reasons_bn.append(f"রোপণের {d.dat} দিন পর জমির পানির সঞ্চয় {_fmt(d.level_mm)} মিমি, ন্যূনতম সীমা {_fmt(d.threshold_mm)} মিমি।")
    query.append("water level threshold re-flooded alternate wetting drying")
    if d.rain_fc_mm >= 1:
        reasons_en.append(f"About {_fmt(d.rain_fc_mm)} mm of rain is forecast over the next 2 days, so part of the need is left to rain.")
        reasons_bn.append(f"আগামী ২ দিনে প্রায় {_fmt(d.rain_fc_mm)} মিমি বৃষ্টির পূর্বাভাস আছে, তাই চাহিদার একাংশ বৃষ্টির জন্য রাখা হয়েছে।")
    if d.sensitive:
        reasons_en.append("The crop is in a water-sensitive stage, so the field is kept ponded.")
        reasons_bn.append("ফসল এখন পানির প্রতি সংবেদনশীল পর্যায়ে আছে, তাই জমিতে পানি জমিয়ে রাখা হচ্ছে।")
        query.append("flowering sensitive ponded stress")
    if "PLANNED_DEFICIT" in d.flags:
        reasons_en.append(f"Forecast sunshine allows only about {_fmt(d.capacity_fc_m3)} m3 tomorrow; the plan cannot fully "
                          "meet the minimum level, so maximum pumping is advised. This is reported, not hidden.")
        reasons_bn.append(f"আগামীকাল পূর্বাভাসিত রোদে প্রায় {_fmt(d.capacity_fc_m3)} ঘনমিটার পাম্প করা যাবে; পরিকল্পনায় ন্যূনতম স্তর "
                          "পুরোপুরি রক্ষা করা যাচ্ছে না, তাই সর্বোচ্চ পাম্পিং পরামর্শ দেওয়া হলো।")
        query.append("solar pump cloudy sunlight volume")
    kb = retrieve(" ".join(query), k=2)
    if lang == "en":
        text = " ".join([action_en] + reasons_en + [f"{x['en']} [{x['ref']}]" for x in kb]) + f" Data: {d.data_note}"
    else:
        text = " ".join([action_bn] + reasons_bn + [f"{x['bn']} [{x['ref']}]" for x in kb]) + \
            " তথ্যসূত্র: নাসা পাওয়ার গ্রিড ডেটা; মাঠ পর্যায়ের পরিমাপ নয়।"
    allowed = allowed_numbers(d)
    return {"text": text, "allowed": allowed, "citations": [x["ref"] for x in kb]}


def allowed_numbers(d: Decision) -> set[str]:
    vals = {_fmt(d.pump_m3), _fmt(d.pump_mm), _fmt(d.level_mm), _fmt(d.threshold_mm), str(d.dat),
            _fmt(d.rain_fc_mm), _fmt(d.capacity_fc_m3), "2", "15", "56", "3"}
    vals |= {v.lstrip("-") for v in vals}
    return vals


_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def extract_numbers(text: str) -> list[str]:
    t = text.translate(EN_DIGITS)
    t = re.sub(r"\[[^\]]*\]", "", t)          # citation keys are not quantities
    t = t.replace("FAO-56", "FAO 56")
    return [m.group(0).lstrip("-") for m in _NUM.finditer(t)]


def check_numbers(text: str, allowed: set[str]) -> list[str]:
    """Return numbers present in `text` that are not supported by the decision record."""
    return [n for n in extract_numbers(text) if n not in allowed]


def llm_prompt(d: Decision, question: str, lang: str = "en") -> str:
    kb = retrieve(question + " " + d.season, k=3)
    facts = "\n".join(f"- {k} = {v}" for k, v in d.__dict__.items())
    src = "\n".join(f"[{x['ref']}] {x['en']}" for x in kb)
    return (f"You explain irrigation decisions to a rice farmer in {'Bangla' if lang == 'bn' else 'English'}.\n"
            "Use ONLY the facts and sources below. Do not introduce any number that is not in FACTS. "
            "Do not change the decision. If the question cannot be answered from these, say you do not know.\n"
            f"FACTS:\n{facts}\nSOURCES:\n{src}\nQUESTION: {question}\n")
