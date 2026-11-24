# Experiment register

| ID | Script | Config / data | Seed | Outputs | Status |
|---|---|---|---|---|---|
| E00 | experiments/e00_data.py | POWER daily/hourly 2001–2025, ERA5 | – | results/tables/e00_*, fig_climate, fig_data_crosscheck | done |
| E01 | experiments/e01_forecast.py, e01_evaluate.py | rolling origin, test 2015–2025, leads 1–7 | 20261124 | results/e01_forecasts.pkl (git-ignored), e01_manifest.json, tables/e01_*, fig_forecast_skill | done |
| E02 | experiments/e02_scheduling.py | design 3.38 kWp/ha (Boro, 15 m), strategies CF/FI/AWD/AWD-R/SA-MPC/ORACLE | 20261124 (forecasts) | tables/e02_*, e02_traces.pkl, e02_manifest.json | done |
| E02b | experiments/e02b_fixed_array.py | array fixed 3.38 kWp/ha; gw 8/15/20/25 m; eta_ww 0.35/0.55 | – | tables/e02b_fixed_array.csv | done |
| E03/E04 | experiments/e03_figures.py | from E02 outputs; explanation audit | 20261124 | figures, tables/e03_*, e04_explanation_audit.csv | done |
| E05 | experiments/e05_diagram.py | – | – | fig_framework | done |
| E06 | experiments/e06_thesis_tables.py | – | – | thesis/tables/*.csv | done |

Development years for scheduler design: 2010–2014 (climatological forecasts). Test years: 2015–2025 (never used for design).
