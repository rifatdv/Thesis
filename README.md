# Solar Intelligence

Forecast-aware, solar-constrained decision support and simulation framework for rice irrigation (Aus, Aman, Boro) in Naogaon, Bangladesh. Thesis research project — all results are **simulation-based**; no field validation has been performed.

## Status (2026-11-24)
- Data: NASA POWER daily/hourly 2001–2025, ERA5 (Open-Meteo), SoilGrids — downloaded and logged (`data/metadata/`).
- Models: FAO-56 ET₀, paddy water balance, pvlib PV, solar pump, ML forecasts, SA-MPC scheduler + baselines, grounded bilingual explanation layer (`src/solarintel/`).
- Experiments E00–E06 complete (`experiments/`, `results/`); 31 tests passing (`tests/`).
- Thesis manuscript: `thesis/chapters/*.md` → `thesis/build/Solar_Intelligence_Thesis.docx` / `.pdf`.
- Mobile app: **not started** (deferred until thesis is reviewed).

## Reproduce
```bash
python -m venv .venv && .venv/Scripts/python -m pip install numpy pandas scipy scikit-learn matplotlib pvlib pytest requests xgboost python-docx latex2mathml lxml pywin32 pymupdf
export PYTHONPATH=src PYTHONIOENCODING=utf-8
.venv/Scripts/python -m solarintel.data_fetch          # data (logged, checksummed)
.venv/Scripts/python research/literature/verify_refs.py # Crossref-verified bibliography
.venv/Scripts/python -m pytest -q tests
.venv/Scripts/python experiments/e00_data.py
.venv/Scripts/python experiments/e01_forecast.py && .venv/Scripts/python experiments/e01_evaluate.py
.venv/Scripts/python experiments/e02_scheduling.py && .venv/Scripts/python experiments/e02b_fixed_array.py
.venv/Scripts/python experiments/e03_figures.py && .venv/Scripts/python experiments/e05_diagram.py
.venv/Scripts/python experiments/e06_thesis_tables.py
.venv/Scripts/python thesis/build_thesis.py --pdf       # needs Microsoft Word for PDF
```

## Layout
`research/` protocol, literature search & verification · `data/` raw (git-ignored), metadata · `src/solarintel/` engine · `experiments/` scripts · `results/` tables, figures, manifests · `thesis/` manuscript sources, tables, bibliography, build · `docs/` decision log, registers, original instructions · `tests/`.
