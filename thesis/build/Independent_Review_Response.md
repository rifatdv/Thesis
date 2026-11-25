# Response to the Independent Thesis Review — Solar Intelligence

**Original:** `thesis/build/original_v1/Solar_Intelligence_Thesis.docx/.pdf` (tag `thesis-v1`, 94 pages) ·
**Revised:** `thesis/build/Solar_Intelligence_Thesis_Revised.docx/.pdf` (97 pages) · Scientific detail:
`Scientific_Correction_Report.md` · Decision log entry: D-6B-013.

No experiment was re-run, no hypothesis or registered criterion was changed, no negative finding was removed, and no
result was modified. Locations give printed page numbers of the original version (verified against `original_v1`).

| # | Finding | Original location | Verification evidence | Correction | Status |
|---|---|---|---|---|---|
| 1 | Q in m³/h vs m³/s in Eq. (4.8) | §4.3.5, Eq. (4.8), p. 36 | `pump.py: power_in` divides Q by 3600 — code correct | Equation shows Q/3600 and units | Corrected (text) |
| 2 | Algorithm 4.1 Step 6; anticipation; recourse; budget | §4.4.3, Table 4.1, p. 39 | `mpc.py`: forecast-based bounds, single shared v₀, budget in LP and simulator; Step 6 uses realised capacity but delivered volume = min(v_refill, C_t, V_left) — identical to an implementable request | Step 6 and text describe the operational rule and the equivalence; reliability metric excluded (§3.10) | Verified; text corrected |
| 3 | 3 vs 4 flagged LLM answers | §5.6.3, Table 5.12, p. 57 | `runs.jsonl`: 3 numeric failures (sizing) + 1 citation failure (knowledge) | Explained in text; new Table 5.13 | Reconciled |
| 4 | Report LLM metrics separately; citations without citations; abstract | Abstract; §5.4 H5; §5.6.3 | Registered checks pass answers without numbers/citations; only 1/48 answers cited (invalid) | Table 5.13 (accuracy 39.6 %, numeric 93.8 % registered / 85.7 % conditional, citation 97.9 % registered / 0 of 1 conditional, refusal 1/8); abstract updated; Ch. 6–7 claims removed | Corrected |
| 5 | Non-inferiority claim | §5.4 H3, pp. 52–53 | Margin 5 mm registered in PROTOCOL.md; registered median CI degenerate [0,0]; two test season-years | Supplementary mean-based one-sided bound (Boro 0.138 mm < 5 mm; Table 5.8); margin adequacy and retrospective nature stated; test described as descriptive | Corrected |
| 6 | Retrospective vs chronological test | Ch. 5 throughout; abstract; Ch. 6–7 | All-years run includes sizing/tuning years | Two evidence types defined at the start of Ch. 5 and labelled everywhere | Corrected |
| 7 | AWD trigger (+10 mm vs +20 mm) | §4.4.4, p. 39 | `sim.rule_decision`: min + 10 mm in AWD periods; fixed 20 mm ponding when ponding is required | Text states both rules | Corrected (text) |
| 8 | Groundwater sensitivity vs shut-off head | §5.1.4; Table 5.11; Fig. 5.9 | Installed pump shut-off 22.1 m (infeasible at 28 m); sensitivity re-matches pump (shut-off 39 m) | Labels "array fixed, pump re-matched"; §5.1.4 explains | Verified consistent; clarified |
| 9 | Origin of the 80 % budget | §5.3.4, Table 5.7, p. 52 | `e04`: cap from AWD runs of the test seasons | Labelled retrospective diagnostic experiment | Relabelled |
| 10 | Chapter 2 claim audit | Ch. 2 | Every cited claim checked against stored abstracts / saved documents (FAO-56, CHIRPS v3 readme, IDCOL, SREDA HTML) | Acharjee (Ch. 1–2), Muñoz-Sabater latency (Ch. 2, 3, 6), Bergmeir, Norton, Mojid corrected; all others confirmed | Corrected |
| 11 | Literature search method; no absolute novelty | Ch. 2 intro (referred to a non-existent Appendix A section) | `research/literature/lit.py`; search engines not logged | New Appendix D (procedure, counts 60 → 59 verified → 50 + 9 web cited, limitation stated); Ch. 2 described as focused narrative review; no "first/novel" claims found | Corrected |
| 12 | SS-MPC as application-specific contribution | Ch. 1 objectives/contributions; §4.4.3; §6.4 | — | Reworded: application of two-stage stochastic MPC [Mayne], contribution is the formulation and evaluation | Corrected |
| 13 | Simulated vs real-world performance | Abstract; §1.7; §5.7; Ch. 6–7 | — | "In simulation" / "simulated" qualifiers; explicit statement that results are not field performance | Corrected |
| 14 | Verify all 59 references | References | `thesis/verify_references.py`: 54 DOI (Crossref title+year), 5 arXiv (title), 9 web (evidence files) | 59/59 verified; IEEE order by first citation (builder); claim relevance checked under item 10 | Verified |
| 15 | Readability; unsupported causal explanations | §5.2.1, §5.6.1, §5.6.2, §6.1.2 | Water-balance components (perc −19.1 mm, overflow 0) | Causal claims qualified; unsupported "overflow" removed; repetition in Ch. 7 reduced | Corrected |
| 16 | Blank preliminary page x | p. x | Word TOC field spill | TOC/LOF/LOT entries single-spaced (Word built-in styles set at export); TOC now vi–viii; no blank page | Corrected |
| 17 | Nearly empty pages 59 and 67 | pp. 59, 67 | Chapter-end overflow of 2–3 lines | Text tightened; short tables (≤ 13 rows) kept on one page; every page measured: only remaining sparse pages are the acknowledgement placeholder, the natural ends of the LOF/LOT, and the end of Ch. 4 (~10 lines) | Corrected |
| 18 | Reset numbered lists | §5.7 Key Findings, p. 58 (continued at 18–19 on p. 59) | python-docx shared numbering | Each list gets its own numbering instance (restart at 1); verified in the PDF | Corrected |
| 19 | "Eq. Eq." / "Eqs. Eq." | §4.3.5, Table 4.1 | Builder inserted "Eq." in cross-references | Cross-references render as "(4.8)"; 0 duplicates in PDF | Corrected |
| 20 | LOF/LOT in TOC | TOC | Lists were plain paragraphs | LOF/LOT are level-1 headings; listed in TOC | Corrected |
| 21 | Variable names in table headings | Tables 3.3, 5.2, 5.6, 5.7, 5.11, 5.12, 5.14 | e.g. "V_d", "RAIN-AWARE", "S+P=5", "out_of_scope", θ without units | Professional labels and units in all thesis tables | Corrected |
| 22 | Symbols, numbering, captions, cross-refs, margins, fonts, page numbers | Whole document | Automated PDF checks (no "Error!", no unresolved fields, margins 1.5″/1″, TNR, roman → arabic at Ch. 1) + visual inspection | Verified; errors above fixed | Verified |
| 23 | Editable equations and updateable fields | Whole document | Builder writes OMML equations and Word fields (TOC/LOF/LOT/PAGE) | Preserved | Verified |
| 24 | Render and inspect every page | Whole document | All 97 pages rendered to contact sheets and inspected | Issues found during inspection fixed (Table 2.1 split, TOC spill, Ch. 7 overflow, header labels) | Done |

**Not changed by design:** the registered hypotheses and their outcomes (H1 supported; H2 not supported; H3 supported
for Boro, retrospectively; H4 not supported; H5 not supported), all results, and the placeholders for student ID,
supervisor, department, approval, date and acknowledgement, which only the author can complete.
