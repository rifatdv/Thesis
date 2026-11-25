# Appendix A: Research Protocol and Decision Log {-}

The research protocol was written and committed to version control on 24 November 2026, before any model was trained or any test-period result was computed (`research/PROTOCOL.md`). It defines the research questions, the hypotheses H1–H5 with a significance level of 0.05, the data period and chronological split, the four simulation sites, the strategies and the metrics. Every later change was recorded in a decision log (`docs/DECISION_LOG.md`) before the affected experiment was run, or, for errors found afterwards, as soon as they were found. @tbl:decisions lists the entries.

| Entry | Decision or event | Timing relative to results |
|---|---|---|
| D-001 | XGBoost and language-model evaluation moved to a Colab T4 GPU; language model in FP16 instead of CPU/BF16; environments pinned | Before the affected experiments |
| D-002 | File transfer between laptop and Colab through Google Drive with SHA-256 verification | Before transfer |
| D-2A-001 | Crop calendars from BAMIS, because BRRI pages contained spam | Before model training |
| D-2A-002 | ERA5 used for rainfall and wind (ERA5-Land values null); Saxton–Rawls soil hydraulics; groundwater as scenario | Before model training |
| D-2A-003 | Operational forecast setting: ERA5-Land excluded, NASA POWER lagged 3 days | Before model training |
| D-2A-004 | Root-zone depth 0.5 m (FAO-56 lower bound) | Before any simulation |
| D-2A-005/006 | Sizing: seven-day reliability criterion; land preparation excluded from the design volume | After training-year sizing results; before validation and test |
| D-2A-007/008 | Land-preparation window per site and season; reliability against time-varying demand | After training-year sizing results; before validation and test |
| D-6B-003 | Independent review of the sizing changes | Before scheduling |
| D-6B-004/009 | Checkpoint concurrency incident: recomputation verified the stored results (differences ≤ 1.4 × 10⁻¹⁴ from parallel random forests); data frozen; provenance checks added; earlier audit statement corrected | Before model selection |
| D-6B-005/007 | Pump start-up power found to depend on the lookup-table resolution; replaced by an explicit threshold that reproduces the earlier values (author decision) | Before scheduling |
| D-6B-006 | SMAP unavailable through NASA POWER; IMERG available but not added to frozen inputs | Before scheduling |
| D-6B-008/010 | Scheduling made resumable with provenance; sections run in parallel processes (order-independent) | Before scheduling results |
| D-6B-011 | Documentation corrected: the advisor does not replace failing answers with a template | After the language-model evaluation (no result changed) |
| D-6B-012 | Strategy-name error that disabled rainfall-aware irrigation in the NWP-driven arm fixed; only that arm recomputed | After the first scheduling run; found during result verification |
| D-6B-013 | Independent review corrections: equation units, algorithm description, statistical wording, LLM metric definitions, literature claims; supplementary non-inferiority and LLM metrics computed from existing outputs | After all results; no experiment re-run, no hypothesis changed |
: Entries of the decision log. {#tbl:decisions}

# Appendix B: Dataset Registry {-}

@tbl:datasets in Chapter 3 summarises the datasets. The complete registry, with retrieval dates, URLs, native resolutions, latency and data category of each source, is provided in `datasets/DATASET_REGISTRY.md` and as the Excel workbook `datasets/excel/Dataset_Registry.xlsx`. Every downloaded file is listed with its SHA-256 checksum in `datasets/metadata/raw_sha256.json`, and the frozen processed tables in `datasets/metadata/processed_freeze_sha256.json`. @tbl:workbooks lists the twelve Excel workbooks; each contains Dataset, Metadata, Data Dictionary, Source Information and Data Quality Summary sheets, with a Parquet copy of every data sheet.

| Workbook | Content | Data category |
|---|---|---|
| NASA_POWER_2015_2025 | Daily and hourly irradiance, temperature, humidity, wind, pressure, cloud, rainfall (4 sites) | Satellite-derived and reanalysis |
| CHIRPS_2015_2025 | Monthly rainfall at the 11 upazila pixels and the full Naogaon grid | Satellite-derived (station-blended) |
| ERA5_2015_2025 | Daily rainfall, irradiance, wind, ET₀ (11 upazilas) | Reanalysis |
| ERA5_LAND_2015_2025 | Daily meteorology and hourly soil moisture (11 upazilas) | Reanalysis |
| SoilGrids | Texture, bulk density, organic carbon; derived hydraulic parameters | Estimated and derived |
| Rice_Crop_Calendar | BAMIS stage weeks, season dates 2015–2025, land-preparation windows, FAO-56 Kc | Estimated and derived |
| Groundwater_Parameters | Water-table scenarios and data availability | Scenario assumption |
| Solar_Panel_Parameters | Module, PV system parameters and sized systems | Estimated, scenario and derived |
| Water_Pump_Parameters | Pump model parameters, example curve, sizing at four heads | Scenario and derived |
| Archived_Weather_Forecasts | Hourly ECMWF IFS and GFS forecasts, leads 1–7 days (2024–2025) | Archived forecast |
| Master_Dataset_2015_2025 | Harmonised daily table of the four sites (the frozen model input) | Mixed, per variable |
| Dataset_Registry | Registry, workbook index and raw-file checksums | Metadata |
: Excel workbooks of the study datasets. {#tbl:workbooks}

# Appendix C: Reproducibility Instructions {-}

The complete research is reproducible from the project repository. The following steps reproduce every result in this thesis.

1. **Environment.** Create a Python 3.12 environment with the versions listed in @tbl:env (`colab/setup_env.sh` creates the same environment on Google Colab).
2. **Data.** Run `python -m solarintel.acquire all` to download the raw data, or use the archived files in `datasets/raw`; their checksums are listed in `datasets/metadata/raw_sha256.json`. Run `experiments/e01_data.py` to build the processed tables and `experiments/check_preprocessing.py` to confirm that they equal the frozen versions.
3. **Forecasting.** Run `experiments/e02_forecast.py` with the parts `cpu`, `gpu` (on a CUDA GPU with `SI_XGB_DEVICE=cuda`), `select`, `sched_cpu`, `sched_gpu` and `final`, then `experiments/e02b_feature_importance.py`. `experiments/audit_forecast_checkpoints.py` verifies the checkpoints.
4. **Requirements, sizing and pump.** Run `experiments/e03_requirements_sizing.py` and `experiments/e03b_pump_simulation.py`.
5. **Scheduling.** Run `experiments/e04_scheduling.py`; it resumes automatically and refuses to mix outputs produced from different inputs or code.
6. **Language model.** Run `experiments/e05_llm.py` with `SI_LLM_DEVICE=cuda` and `SI_LLM_DTYPE=float16` on a GPU.
7. **Statistics, tables and figures.** Run `experiments/e06_statistics.py`, `experiments/e07_figures.py`, `experiments/e08_thesis_figures.py` and `thesis/facts.py`; build the thesis with `python thesis/build_thesis.py --pdf`.

Alternatively, the twelve notebooks in `notebooks/` (01 Dataset Validation to 12 Final Research Results) run the same steps on a local computer or on Google Colab, reuse completed and verified checkpoints, and keep their outputs. The random seed is 20261124 throughout. All numerical results quoted in Chapters 5–7 are computed by `thesis/facts.py` from the result files and stored in `thesis/facts.json`.

# Appendix D: Literature Search and Verification Procedure {-}

The literature review is a focused narrative review, not a systematic review. Candidate sources were identified through targeted searches on the topics needed to build and evaluate the framework: groundwater and irrigation demand in north-west Bangladesh, solar irrigation in Bangladesh and South Asia, alternate wetting and drying, forecast-based paddy irrigation, photovoltaic pump modelling, scheduling and sizing, machine-learning forecasting of rainfall and irradiance, forecast verification and resampling statistics, model predictive control, the data products used, and grounded language models for agricultural advice. The search engines and query strings used to find candidates were not logged, which is a limitation of the review: it cannot be ruled out that relevant studies were missed.

Every candidate was then processed by a scripted verification pipeline (`research/literature/lit.py`). Sources with a DOI were resolved through the Crossref API and their title, authors, year, venue and pages were recorded; preprints were resolved through the arXiv API; abstracts were retrieved from Crossref, OpenAlex or Semantic Scholar where available. Of 60 candidate journal articles, books and preprints, 59 were verified (54 by DOI and 5 by arXiv identifier) and one whose DOI could not be resolved was excluded; 50 of the verified records are cited and the other nine are not cited. Reports, data documentation and web pages (FAO-56, BAMIS, SREDA, IDCOL, NASA POWER, CHIRPS v3, geoBoundaries, Open-Meteo) were saved locally with their retrieval date and are cited as web sources. During the revision of this thesis, every reference cited in the text was re-verified automatically (`thesis/verify_references.py`): all DOI-based records matched Crossref in title and year, all arXiv records matched the arXiv title, and the saved evidence existed for every web source (59 of 59; `thesis/reference_verification.csv`). Every substantive claim attributed to a source in Chapter 2 was re-checked against the source's abstract or saved text; claims that the available text did not support were corrected or removed (Independent Review Response, item 10).
