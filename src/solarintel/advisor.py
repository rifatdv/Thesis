"""Grounded bilingual (English/Bangla) LLM advisory layer.

The LLM (Qwen2.5-1.5B-Instruct; device/dtype per docs/DECISION_LOG.md D-001) never computes quantities. It answers by:
  1. calling structured tools that return outputs of the scientific engine (irrigation decision, sizing), and
  2. retrieving passages from a corpus of verified documents (RAG) and citing them by document id.
Every answer is then checked by a deterministic validator that extracts (value, unit) pairs - in English or
Bangla digits/units - and verifies each against the tool outputs, and checks that cited ids were retrieved.
Invalid answers are regenerated once with feedback. The regenerated answer is returned whether or not it passes;
its validator result is recorded (numeric_ok, citation_ok), so failures remain visible in the evaluation.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "models" / "llm" / "Qwen2.5-1.5B-Instruct"
BN2EN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
EN2BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

# unit vocabulary -> canonical unit
UNITS = {
    "m3/h": [r"m³/h", r"m3/h", r"ঘনমিটার/ঘণ্টা", r"ঘনমিটার প্রতি ঘণ্টা"],
    "m3": [r"m³", r"m3", r"cubic met(?:re|er)s?", r"ঘনমিটার", r"ঘন মিটার"],
    "mm": [r"mm", r"মিমি", r"মিলিমিটার"],
    "kWh": [r"kWh", r"কিলোওয়াট-ঘণ্টা", r"কিলোওয়াট ঘণ্টা", r"ইউনিট"],
    "kWp": [r"kWp", r"কিলোওয়াট-পিক", r"কিলোওয়াট পিক"],
    "kW": [r"kW\b", r"কিলোওয়াট(?![\s-]*(?:ঘণ্টা|পিক))"],
    "W": [r"W\b", r"Wp", r"ওয়াট"],
    "h": [r"hours?", r"hrs?", r"h\b", r"ঘণ্টা", r"ঘন্টা"],
    "%": [r"%", r"percent", r"শতাংশ"],
    "panels": [r"panels?", r"modules?", r"প্যানেল", r"মডিউল"],
    "days": [r"days?", r"দিন"],
}
_unit_re = "|".join(f"(?P<{k.replace('/', '_').replace('%', 'pct')}>{'|'.join(v)})" for k, v in UNITS.items())
NUM_UNIT = re.compile(r"(?<![\w.])(-?\d+(?:[.,]\d+)?)\s*(?:" + _unit_re + ")", re.IGNORECASE)


def canon_unit(m: re.Match) -> str:
    for k in UNITS:
        if m.group(k.replace("/", "_").replace("%", "pct")):
            return k
    return "?"


def extract_quantities(text: str) -> list[tuple[float, str]]:
    t = re.sub(r"\[[^\]]*\]", " ", text.translate(BN2EN))
    out = []
    for m in NUM_UNIT.finditer(t):
        out.append((float(m.group(1).replace(",", "")), canon_unit(m)))
    return out


def allowed_quantities(tool_outputs: list[dict]) -> list[tuple[float, str]]:
    allowed = []
    for o in tool_outputs:
        for k, v in o.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                u = k.rsplit("_", 1)[-1] if "_" in k else ""
                u = {"m3h": "m3/h", "pct": "%", "kwh": "kWh", "kwp": "kWp", "kw": "kW", "w": "W", "hours": "h"}.get(u.lower(), u)
                allowed.append((float(v), u))
    return allowed


def check_answer(text: str, tool_outputs: list[dict], retrieved_ids: set[str]) -> dict:
    allowed = allowed_quantities(tool_outputs)
    bad = []
    q = extract_quantities(text)
    for val, unit in q:
        ok = any(u == unit and (abs(val - a) <= max(0.51, 0.01 * abs(a))) for a, u in allowed)
        if not ok:
            bad.append((val, unit))
    cited = set(re.findall(r"\[(D\d+)\]", text))
    return {"n_quantities": len(q), "unsupported": bad, "cited": sorted(cited),
            "bad_citations": sorted(cited - retrieved_ids), "numeric_ok": not bad, "citation_ok": not (cited - retrieved_ids)}


# ------------------------------------------------------------------ corpus and retrieval
@dataclass
class Corpus:
    docs: list[dict] = field(default_factory=list)   # {id, key, title, text}

    def build_index(self):
        self.vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        self.mat = self.vec.fit_transform([d["title"] + " " + d["text"] for d in self.docs])

    def search(self, query: str, k: int = 3) -> list[dict]:
        s = cosine_similarity(self.vec.transform([query]), self.mat).ravel()
        idx = [i for i in np.argsort(-s)[:k] if s[i] > 0]
        return [{"doc_id": self.docs[i]["id"], "source": self.docs[i]["key"], "title": self.docs[i]["title"],
                 "passage": self.docs[i]["text"][:600]} for i in idx]


def build_corpus(content_verified_keys: list[str], extra_docs: list[dict]) -> Corpus:
    docs = []
    for k in content_verified_keys:
        r = json.loads((ROOT / "research" / "literature" / "sources" / f"{k}.json").read_text(encoding="utf-8"))
        ab = r.get("abstract") or r.get("crossref_abstract") or r.get("s2_abstract") or ""
        if ab:
            docs.append({"key": k, "title": r.get("title", ""), "text": re.sub(r"\s+", " ", ab)})
    docs += extra_docs
    for i, d in enumerate(docs, 1):
        d["id"] = f"D{i}"
    c = Corpus(docs)
    c.build_index()
    return c


# ------------------------------------------------------------------ tools schema
TOOLS = [
    {"type": "function", "function": {
        "name": "get_irrigation_advice",
        "description": "Return the scientific engine's irrigation decision for a field on a date (volume, depth, pump hours, energy, water level, growth stage, stress probability, forecast rain).",
        "parameters": {"type": "object", "properties": {
            "site": {"type": "string", "enum": ["Porsha", "Niamatpur", "Naogaon Sadar", "Atrai"]},
            "season": {"type": "string", "enum": ["Aus", "Aman", "Boro"]},
            "date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["site", "season", "date"]}}},
    {"type": "function", "function": {
        "name": "get_system_sizing",
        "description": "Return the solar pumping system sized by the engine for a site and season (PV kWp, number of panels, pump flow, design daily volume).",
        "parameters": {"type": "object", "properties": {
            "site": {"type": "string", "enum": ["Porsha", "Niamatpur", "Naogaon Sadar", "Atrai"]},
            "season": {"type": "string", "enum": ["Aus", "Aman", "Boro"]}}, "required": ["site", "season"]}}},
    {"type": "function", "function": {
        "name": "search_documents",
        "description": "Search verified agricultural and technical documents. Use English keywords. Returns passages with doc_id for citation.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]

SYSTEM = {
    "en": ("You are an irrigation advisor for rice farmers in Naogaon, Bangladesh. Always call the tools to get numbers; "
           "never calculate or invent any number yourself. Copy numbers and units exactly as the tools return them. "
           "Cite documents as [D#] using doc_id from search_documents. If the tools and documents do not contain the "
           "answer, say that you do not know. Answer in English, in at most 5 sentences."),
    "bn": ("আপনি নওগাঁর ধানচাষিদের সেচ পরামর্শদাতা। সংখ্যা পেতে সবসময় টুল ব্যবহার করুন; নিজে কোনো সংখ্যা হিসাব বা "
           "অনুমান করবেন না। টুল যে সংখ্যা ও একক দেয় হুবহু তা লিখুন (একক যেমন m³, mm, kWh, ঘণ্টা)। নথি উল্লেখ করুন [D#] আকারে। "
           "উত্তর জানা না থাকলে বলুন আপনি জানেন না। উত্তর বাংলায়, সর্বোচ্চ ৫ বাক্যে দিন। নথি খুঁজতে search_documents-এ ইংরেজি শব্দ দিন।"),
}


class LocalLLM:
    def __init__(self, model_dir: Path = MODEL_DIR, max_new_tokens: int = 220):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        torch.manual_seed(0)
        self.torch = torch
        # device/dtype (docs/DECISION_LOG.md D-001): default CPU + bfloat16 (original); Colab T4 uses cuda + float16
        self.device = os.environ.get("SI_LLM_DEVICE", "cpu")
        self.dtype = os.environ.get("SI_LLM_DTYPE", "bfloat16")
        self.tok = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForCausalLM.from_pretrained(model_dir, dtype=getattr(torch, self.dtype)).to(self.device)
        self.model.eval()
        self.config = {"device": self.device, "dtype": self.dtype, "gpu": torch.cuda.get_device_name(0)
                       if self.device == "cuda" else None, "torch": torch.__version__}
        self.max_new = max_new_tokens

    def chat(self, messages: list[dict], tools=None) -> str:
        prompt = self.tok.apply_chat_template(messages, tools=tools, add_generation_prompt=True, tokenize=False)
        ids = self.tok(prompt, return_tensors="pt").to(self.device)
        with self.torch.no_grad():
            out = self.model.generate(**ids, max_new_tokens=self.max_new, do_sample=False)
        return self.tok.decode(out[0, ids["input_ids"].shape[1]:], skip_special_tokens=True)


TOOL_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def run_advisor(llm: LocalLLM, question: str, lang: str, tool_impl: dict, max_rounds: int = 3) -> dict:
    msgs = [{"role": "system", "content": SYSTEM[lang]}, {"role": "user", "content": question}]
    outputs, retrieved, calls = [], set(), []
    t0 = time.time()
    text = ""
    for _ in range(max_rounds + 1):
        text = llm.chat(msgs, tools=TOOLS)
        tc = TOOL_CALL.findall(text)
        if not tc:
            break
        msgs.append({"role": "assistant", "content": text})
        for raw in tc:
            try:
                c = json.loads(raw)
                name, args = c["name"], c.get("arguments", {})
                res = tool_impl[name](**args)
            except Exception as exc:  # noqa: BLE001
                name, args, res = "error", {}, {"error": f"{type(exc).__name__}: {exc}"[:200]}
            calls.append({"name": name, "args": args})
            if name == "search_documents" and isinstance(res, list):
                retrieved |= {r["doc_id"] for r in res}
            elif isinstance(res, dict):
                outputs.append(res)
            msgs.append({"role": "tool", "content": json.dumps(res, ensure_ascii=False)})
    final = TOOL_CALL.sub("", text).strip()
    chk = check_answer(final, outputs, retrieved)
    regenerated = False
    if not (chk["numeric_ok"] and chk["citation_ok"]):
        regenerated = True
        fb = ("Your answer contained numbers or citations not supported by the tool outputs: "
              f"{chk['unsupported']} {chk['bad_citations']}. Rewrite it using only the tool values and retrieved doc_ids.")
        msgs += [{"role": "assistant", "content": final}, {"role": "user", "content": fb}]
        final2 = TOOL_CALL.sub("", llm.chat(msgs)).strip()
        chk2 = check_answer(final2, outputs, retrieved)
        final, chk = final2, chk2
    return {"answer": final, "check": chk, "tool_calls": calls, "tool_outputs": outputs, "retrieved": sorted(retrieved),
            "regenerated": regenerated, "seconds": round(time.time() - t0, 1)}
