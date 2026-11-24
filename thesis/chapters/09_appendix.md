# Appendix A: Research Protocol and Decision Log {-}

The research protocol (`research/protocol.md`) was committed to version control on 24 November 2026, before any test-period outcome was inspected. It fixed the research questions, hypotheses H1–H5, the test period (2015–2025), the metrics, the strategies and the sensitivity ranges. Design decisions taken afterwards are listed in `docs/decision_log.md`, each with its date and justification. The decisions that affect the scheduler are as follows:

- **D6:** fix of the AWD-R refill logic;
- **D7:** opportunistic pumping;
- **D8:** the climatological terminal buffer.

All three were made on development years 2010–2014 only, and the design was frozen before the test evaluation. Their effects on the test years are reported separately as ablations (@tbl:ablation).

# Appendix B: Reproducibility {-}

Software: Python 3.12.10 with NumPy 2.5.5, pandas 3.1.1, SciPy 1.18.1 (HiGHS), scikit-learn 1.9.1, XGBoost 3.4.1, pvlib 0.16.1 and matplotlib 3.11.2, installed in a project-local virtual environment. The commands below, run from the project root, reproduce every dataset, table and figure. Each experiment writes a manifest containing the code revision and runtime.

| Step | Command | Output |
|---|---|---|
| Data download | `python -m solarintel.data_fetch` (with `PYTHONPATH=src`) | `data/raw/`, `data/metadata/download_log.jsonl` |
| Reference verification | `python research/literature/verify_refs.py` | `thesis/references.bib`, verification log |
| Tests | `python -m pytest -q tests` | 31 tests |
| E00 data | `python experiments/e00_data.py` | climatology, cross-check |
| E01 forecasts | `python experiments/e01_forecast.py`, then `e01_evaluate.py` | forecast predictions and skill |
| E02 scheduling | `python experiments/e02_scheduling.py`, `e02b_fixed_array.py` | strategy, sweep, sensitivity results |
| E03/E04 analysis | `python experiments/e03_figures.py` | figures, explanation audit |
| Diagram, tables | `python experiments/e05_diagram.py`, `e06_thesis_tables.py` | framework figure, thesis tables |
| Manuscript | `python thesis/build_thesis.py --pdf` | DOCX and PDF |
: Reproduction commands. {#tbl:repro}

# Appendix C: Model Parameters {-}

| Parameter | Value | Source / status |
|---|---|---|
| Location, elevation | 24.80° N, 88.93° E; 24 m | NASA POWER grid point |
| Bulk density; θ at 33 / 1500 kPa | 1.35 g cm⁻³; 0.332 / 0.209 m³ m⁻³ | SoilGrids 2.0 (0–30 cm mean) |
| Porosity; drainable porosity | 0.49; 0.155 | Derived (particle density 2.65) |
| Kc ini / mid / end | 1.05 / 1.20 / 0.75 | FAO-56 Table 12 (end within 0.90–0.60) |
| Seepage + percolation (ponded) | 3 mm d⁻¹ (1.5–5) | Scenario |
| S+P multiplier when not ponded | 0.5 | Assumption |
| Bund height; refill target | 150 mm; 50 mm | Assumption; AWD practice |
| Safe-AWD water-table depth | 15 cm | @bouman2007water |
| Effective root zone; puddled layer | 400 mm; 300 mm | Assumption |
| Ponded windows | DAT 0–13; 37–23 d before harvest | Assumption following AWD guidance |
| Final drainage | last 14 d | Assumption |
| Array tilt / azimuth / albedo | 24° / south / 0.2 | Assumption |
| Temperature coefficient; DC derate | −0.0047 K⁻¹; 0.91 | PVWatts standard module; assumption |
| Controller efficiency; pump/PV ratio; minimum load | 0.95; 0.8; 25 % | Assumption |
| Wire-to-water efficiency | 0.45 (0.35–0.55) | Scenario |
| Groundwater depth; drawdown; friction | 15 m (8–25); 3 m; 2 m | Scenario; assumption |
| Conveyance/application efficiency | 0.85 (0.70–0.95) | Scenario |
| Command area | 1 ha | Reference unit |
| MPC horizon, λ, β, margin | 7 d, 0.5, 0.9, 10 mm | Design choice |
| MPC weights w_v, w_u (sensitive), w_o | 1, 20 (40), 0.5 | Design choice |
| Buffer look-ahead | 30 d | Design choice |
| Random seed | 20261124 | Fixed |
: Parameters of the simulation framework. {#tbl:params}
