# Research Protocol — Solar Intelligence (restart)

Registered: 2026-11-24, before any model was trained or any 2024–2025 (test) outcome was computed.
Changes after registration are logged in `docs/DECISION_LOG.md` with reasons.

## 1. Problem
Boro rice in north-west Bangladesh is irrigated mainly from groundwater, and groundwater tables in the
region show significant falling trends (Shamsudduha et al. 2009; Mojid et al. 2019). Solar irrigation pumps
(SIPs) are expanding in Bangladesh (Mitra et al. 2023) but battery-less SIPs deliver water only while
the sun shines. Existing farm practice (fixed schedules, continuous flooding, water-level triggers) uses
neither weather forecasts nor the forthcoming solar-energy budget.

## 2. Research questions
- RQ1 Forecasting: How skilful are rainfall-occurrence, rainfall-amount and daily-irradiance forecasts for
  Naogaon at 1–7 day lead from (a) machine learning on public reanalysis data, under idealised and under
  operational data latency, and (b) archived operational NWP (ECMWF IFS, GFS)?
- RQ2 Requirements: What are the seasonal irrigation water, energy, pump-operating and PV-capacity
  (Wp, number of modules) requirements of Aus, Aman and Boro rice at four Naogaon sites?
- RQ3 Scheduling: Does a scenario-based, solar-constrained stochastic MPC (SS-MPC) reduce irrigation
  withdrawal relative to fixed-schedule, conventional AWD and rainfall-aware irrigation, without increasing
  unmet crop-water demand and simulated stress, under identical constraints?
- RQ4 Uncertainty: How sensitive are requirements and scheduling outcomes to groundwater depth, pump
  efficiency, soil, percolation, irrigation efficiency, PV capacity and forecast error?
- RQ5 Advisory: Can a grounded LLM (RAG + tool calling) explain engine outputs in Bangla and English with
  correct numbers (value + quantity + unit) and correct citations?

## 3. Hypotheses (falsifiable; α = 0.05)
- H1 Under idealised latency, the validation-selected ML model has Brier skill > 0 vs climatology for rain
  occurrence at lead 1 on the test period. Under operational latency, skill is lower (no direction assumed for
  significance).
- H2 Archived ECMWF IFS forecasts have higher Brier skill than operational-latency ML for rain occurrence at
  leads 1–3 on the test period.
- H3 (per season) SS-MPC's seasonal pumped volume is lower than conventional AWD's (paired over site-season
  cases; cluster bootstrap by season-year; 95 % CI of the median paired difference below 0), and its unmet
  crop-water demand is not higher by more than 5 mm per season (non-inferiority margin, CI-based).
- H4 SS-MPC's advantage over AWD shrinks when the PV array is undersized (energy constraint binding).
- H5 The grounded LLM achieves ≥ 95 % numeric-unit consistency and ≥ 90 % citation correctness on a
  documented bilingual test set; a deterministic validator flags all numerically inconsistent answers.
Equivalence is never inferred from non-significance.

## 4. Data and splits
Period 2015-01-01 to 2025-12-31. Train 2015–2021; validation 2022–2023 (model selection, tuning,
scheduler parameter choice); test 2024–2025 (single frozen evaluation). Seasons are assigned to the year
of transplanting; only complete seasons (land preparation to harvest inside the data period) are
evaluated. **Disclosure:** 2024–2025 were used as test years in a superseded earlier attempt (docs/archive);
they are not entirely unseen.

## 5. Sites
Four simulation sites spanning the district's physiographic gradient (High Barind → floodplain), chosen by
elevation and soil before any outcome was computed: Porsha, Niamatpur, Naogaon Sadar, Atrai (upazila centroids,
geoBoundaries/BBS). District-wide context uses all 11 upazilas. Sites sharing a native grid cell of a dataset
are not counted as independent for that dataset; statistical inference clusters by season-year.

## 6. Strategies (identical physics, pump, PV, soil, initial state, land preparation)
S1 fixed schedule; S2 conventional AWD (15 cm threshold); S3 rainfall-aware AWD; S4 SS-MPC (proposed).
Reference bounds: perfect-information MPC (oracle, labelled) and unconstrained-energy runs.

## 7. Metrics
Forecast: MAE, RMSE, R², precision, recall, F1, Brier score, Brier skill, MSE skill. Scheduling: seasonal
pumped volume, unmet crop-water demand, stress days and ET deficit, solar-energy utilisation, pump hours,
delivered volume, energy per m³, constraint violations, decision reliability (share of days where the
advised volume was deliverable).

## 8. Scope
Computational validation only; no field validation; gridded products are not observations; groundwater
depths without public site records are scenarios.
