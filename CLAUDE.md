# Solar Intelligence — Project Instructions (restart brief, 2026-11-24; overrides earlier instructions)

- Title: Solar Intelligence: An AI-Powered Simulation and Decision Support Framework for Sustainable Solar Irrigation of Aus, Aman and Boro Rice in Naogaon, Bangladesh. BSc in CSE undergraduate thesis report (single column, 7 chapters, IEEE numeric citations by first appearance).
- Data period 2015-01-01 to 2025-12-31. Split: train 2015–2021, validation 2022–2023, test 2024–2025 (complete seasons only). Test years overlap the superseded attempt (docs/archive/) — must be disclosed, never called unseen.
- Data dirs: datasets/raw, datasets/processed, datasets/metadata; DATASET_REGISTRY.md mandatory. Multiple Naogaon locations; respect native grid resolution (no pseudo-replication).
- Account for data publication latency when claiming operational forecasting; never use observed future weather as a forecast (oracle runs labelled).
- LLM layer must be a real grounded LLM (RAG + tool calling) or the limitation must be stated; templates are not an LLM. Check numbers with quantities and units.
- Formatting: A4, TNR 12, 1.5 spacing, margins L 1.5in / R,T,B 1in, justified, chapter 16b / heading 14b / sub 12b, captions 10–11 pt, roman prelim pages, arabic from Ch.1, no number on title page, updateable TOC/LOF/LOT, Word equations.
- Never fabricate references, data, results, approvals or signatures. Read sources (not just DOIs) before citing. Report negative results. Mobile app only after user approves the thesis.
- Original instructions: docs/CLAUDE_original.md. Previous attempt audit: docs/archive/.
