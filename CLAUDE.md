# Solar Intelligence — Project Instructions (workspace copy)

Governing instructions are `docs/CLAUDE_original.md` (copied from `F:\Solar-Intelligence-Fresh-Start\CLAUDE.md`), with these confirmed scope updates from the user brief of 2026-11-24:

- Crop: rice (Oryza sativa) only — Aus, Aman and Boro, each evaluated separately. (Replaces the wheat/potato candidates.)
- Location: Naogaon, Bangladesh; study point 24.80 N, 88.93 E. Do not generalise to the district.
- Thesis in academic English; editable manuscript + PDF. Current toolchain: Markdown chapters → DOCX (native equations) → PDF via Word (`thesis/build_thesis.py`). LaTeX if the university requires it.
- Mobile app (Android, Bangla/English, online/offline) only after the thesis and validation are reviewed; must use the validated engine in `src/solarintel/`.

Non-negotiables: no fabricated citations (all DOIs verified via `research/literature/verify_refs.py`; the build aborts on unknown keys), datasets, accuracy or results; simulation ≠ field validation; report negative results; record design changes in `docs/decision_log.md`; never tune on test years 2015–2025.
