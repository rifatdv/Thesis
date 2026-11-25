# Scientific Correction Report — Solar Intelligence thesis (revision 1)

**Date:** 2026-11-25 · **Original version:** git tag `thesis-v1` (commit 6c4f3ba), files preserved in
`thesis/build/original_v1/` (SHA-256 of the DOCX/PDF unchanged) · **Revised version:**
`thesis/build/Solar_Intelligence_Thesis_Revised.docx/.pdf` (97 pages).

## Principles applied

- No experiment was re-run for this revision. No hypothesis, registered criterion, data split or result was changed.
- Where the registered analysis was found to be uninformative, a **supplementary** analysis was computed from the
  existing outputs and reported *in addition to* the registered one (decision log D-6B-013).
- Every number in the abstract and Chapters 5–7 was re-checked against `thesis/facts.json`, which is generated from the
  result files (`thesis/check_numbers.py`; the only unmatched tokens are names, dates, constants and figures quoted
  from cited papers).
- Earlier implementation corrections that preceded this review (D-6B-005/007 pump threshold, D-6B-009 audit policy,
  D-6B-011 advisor documentation, D-6B-012 NWP-arm bug) are unchanged and remain documented in the decision log.

## Scientific findings

### S1 — Units in the pump power equation (review item 1)
- **Location:** Section 4.3.5, Eq. (4.8).
- **Verification:** `src/solarintel/pump.py::Pump.power_in` divides the flow by 3,600
  (`q = np.asarray(q_m3h) / 3600.0`) before computing ρ·g·Q·H, so the implementation is correct (Q in m³ h⁻¹
  converted to m³ s⁻¹). The printed equation omitted the conversion.
- **Correction:** Eq. (4.8) now reads P_in = ρ g (Q/3600) H / (η_p η_m η_vfd), with units stated (P_in in W, Q in m³ h⁻¹,
  H in m). No result changed.
- **Status:** Corrected (text only).

### S2 — Algorithm 4.1, Step 6; non-anticipativity; budget (review item 2)
- **Location:** Section 4.4.3 and Table 4.1, Step 6.
- **Verification (code: `src/solarintel/mpc.py`, `src/solarintel/sim.py`):**
  - The linear programme uses only forecast-derived scenario capacities; today's bound on v₀ is the *mean scenario
    capacity* (`ub[0] = mean(C[:, 0])`), not the realised sunshine.
  - Non-anticipativity: v₀ is a single first-stage variable shared by all scenarios; later volumes are
    scenario-dependent (recourse).
  - The groundwater budget enters the LP (per-scenario sum constraint and `ub[0] ≤ budget_left`), and the simulator
    delivers `min(desired, cap_m3[i], budget)`.
  - Step 6 (risk rule) sets `v0 = min(cap_m3[i], v_refill)` using the day's **realised** capacity. Because the
    simulator delivers `min(request, cap, budget)`, the delivered volume equals `min(v_refill, cap, budget)`, which is
    exactly what a request of v_refill would deliver. The realised capacity therefore gives no information
    advantage; it only changes the *logged request*. This makes the logged "decision reliability" of SS-MPC
    non-comparable, and that metric was not used in the results.
- **Correction:** Step 6 and the surrounding text now describe the operational rule (request the refill volume and pump
  at the available power until the target is reached) and the equivalence argument; the non-anticipativity
  implementation, today's forecast-based bound and the two-level budget enforcement are stated; Section 3.10 explains
  why decision reliability is not reported.
- **Status:** Verified; no information leak; description corrected.

### S3 — LLM: three vs four flagged answers (review item 3)
- **Location:** Section 5.6.3, Table 5.12 (now 5.14).
- **Verification (`results/llm/runs.jsonl`):** 3 answers failed the numeric-unit check (all sizing: qid 13 en, 14 en,
  15 bn) and 1 answer failed the citation check (qid 19 en, knowledge). "Four flagged" was their union. The per-type
  table reports the numeric criterion only.
- **Correction:** the text now explains that the four are 3 numeric + 1 citation failures under two different checks;
  a new Table 5.13 lists each metric with its definition.
- **Status:** Reconciled.

### S4 — Separate LLM metrics; citations; abstract (review item 4)
- **Verification:** the registered checks count answers **without** quantities/citations as correct. 27 of 48 answers
  contained no quantity; only **1 of 48** contained a citation, and that citation was invalid.
- **Correction (new Table 5.13, computed in `e06_statistics.py` from existing runs):**

| Metric | Result |
|---|---|
| Factual accuracy | 19/48 (39.6 %) |
| Numeric-unit consistency, registered | 45/48 (93.8 %) |
| Numeric-unit consistency, answers stating quantities | 18/21 (85.7 %) |
| Citation correctness, registered | 47/48 (97.9 %) — vacuous: only 1 answer cited |
| Citation correctness, answers with citations | 0/1 |
| Out-of-scope refusal | 1/8 (12.5 %) |

  The abstract now reports factual accuracy (39.6 %), the conditional numeric consistency, the near-absence of
  citations and the refusal rate. Chapters 6 and 7 no longer claim correct citations. H5 remains **not supported**
  (registered definitions, unchanged).
- **Status:** Corrected.

### S5 — Non-inferiority claim (review item 5)
- **Location:** Section 5.4, H3 paragraph.
- **Verification:** the 5 mm margin was registered in `research/PROTOCOL.md` before testing (H3). The registered
  95 % CI of the **median** unmet-demand difference is [0, 0] because most site-seasons have zero unmet demand under
  both strategies, so it is uninformative. The test period has two season-years per season, so the cluster bootstrap
  is undefined there.
- **Correction:** supplementary one-sided 95 % upper bound of the **mean** difference (cluster bootstrap over
  season-years, 5,000 resamples; `results/tables/e06_h3_noninferiority_mean.csv`, Table 5.8): Boro mean +0.033 mm,
  upper bound 0.138 mm (6 of 44 site-years worse, max 0.82 mm); Aus/Aman 0. The text states that the margin's
  agronomic adequacy was not established, that the inference is retrospective, and that the two-season-year test is
  descriptive only.
- **Status:** Corrected; claim qualified.

### S6 — Chronological test vs retrospective evidence (review item 6)
- **Correction:** Chapter 5 opens with definitions of the two evidence types; the all-years section is titled
  "Retrospective evaluation 2015–2025"; tables label rows "Chronological test 2024–2025" / "Retrospective 2015–2025";
  the abstract, key findings, Chapter 6 contributions and limitations, and Chapter 7 (objectives, RQ3, conclusion)
  distinguish them. The retrospective evaluation is described as supporting, not independent, evidence (it includes
  the sizing and tuning years).
- **Status:** Corrected.

### S7 — AWD baseline trigger (review item 7)
- **Location:** Section 4.4.4.
- **Verification (`sim.rule_decision`):** `trig = lv[j] + 10 if lv[j] < 0 else 20.0` — in AWD periods the refill
  trigger is the stage minimum + 10 mm (−140 mm); in periods that must stay ponded it is a fixed ponding depth of
  20 mm (not minimum + 10 mm).
- **Correction:** text now states both rules exactly.
- **Status:** Corrected (text only).

### S8 — Groundwater sensitivity vs pump shut-off head (review item 8)
- **Verification:** the *installed* 12 m pump has a shut-off head of 22.1 m and cannot lift from a 25 m water table
  (28 m static head). In the sizing and scheduling sensitivity runs the array is fixed but the pump is re-matched to
  the head (`pump_for_array(..., head_static_m)`), giving a shut-off head of 1.3 × (28 + 2) = 39 m, so those runs
  are feasible. The two results are consistent.
- **Correction:** scenarios relabelled "Groundwater 25 m (array fixed, pump re-matched)" in tables and Figure 5.9;
  Section 5.1.4 states the 39 m shut-off head of the re-matched pump and that the infeasibility applies to the
  installed pump only.
- **Status:** Verified consistent; labels clarified.

### S9 — Origin of the 80 % withdrawal budget (review item 9)
- **Verification (`e04_scheduling.py`):** `caps = test[test.strategy == "AWD"]...pumped_m3.median() * 0.8` — the
  cap is derived from the AWD runs **of the test seasons themselves**.
- **Correction:** the experiment is now titled and described as a *retrospective diagnostic* experiment (Section
  5.3.4, Table 5.7, Chapter 6 and limitations). The result itself is unchanged.
- **Status:** Relabelled.

### S10 — Causal explanation of the SS-MPC saving (review item 15)
- **Verification:** Boro, retrospective: SS-MPC net irrigation 729.7 vs AWD 758.8 mm (−29.1 mm), seepage and
  percolation 283.5 vs 302.6 mm (−19.1 mm), overflow 0 for both, crop ET 465.9 mm for both. The earlier statement
  "loses less water to percolation **and overflow**" was partly unsupported (overflow was zero).
- **Correction:** Section 6.1.2 now reports these numbers, removes the overflow claim, and states that the simulations
  point to, but do not prove, the mechanism. Other causal statements in Sections 5.2.1, 5.6.1 and 5.6.2 were
  qualified.
- **Status:** Corrected.

## Literature findings with scientific consequence

| Source | Finding | Correction |
|---|---|---|
| Acharjee et al. 2017 | Chapter 1 said Boro's crop water requirement "is likely to rise"; the abstract reports rising **daily** ET₀ but **decreasing seasonal** ETc (−6.5 % to −17.6 %) and a small decrease in net irrigation requirement. | Chapters 1 and 2 corrected. |
| Muñoz-Sabater et al. 2021 | Cited for ERA5-Land's "2–3-month release delay"; the abstract does not state a latency. | Attribution removed in Chapters 2, 3 and 6; exclusion of ERA5/ERA5-Land from the operational setting described as a conservative choice. |
| Bergmeir & Benítez 2012 | Cited for "random cross-validation can overstate skill"; the abstract supports blocked CV as standard practice. | Claim narrowed. |
| Norton et al. 2017 | Claim imprecise. | Restated with the reported effects (leaf elongation, tillering, shoot and grain mass). |
| Mojid et al. 2019 | "About two-thirds" | Exact values (65.71 %; 59.72 % below suction limit). |

All 59 references were re-verified (Crossref/arXiv/evidence files; 59/59; `thesis/reference_verification.csv`).
