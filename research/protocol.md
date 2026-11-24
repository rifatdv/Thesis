# Research Protocol (pre-registered before any test-period outcome was inspected)

Date fixed: 2026-11-24. Any later change is recorded in `docs/decision_log.md` with a reason.

## 1. Research problem
Solar photovoltaic (PV) irrigation pumps in north-west Bangladesh deliver water only when the sun shines, while
paddy rice water demand, rainfall and groundwater availability vary by season. Farmers and pump operators use fixed
or water-level-triggered rules that ignore (a) forthcoming rainfall and (b) the forthcoming daily PV energy
budget. In the Barind region, including Naogaon, groundwater levels have declined
(Rahman et al., 2016; Mojid et al., 2019) and irrigation is rationed in some upazilas. This creates a need for scheduling that is
water-saving, energy-feasible and transparent.

## 2. Research questions
- RQ1. Can rainfall occurrence/amount and daily irradiance at 1–7-day lead be predicted for Naogaon from public
  gridded data with skill over climatology and persistence under strictly out-of-sample evaluation?
- RQ2. What are the modelled seasonal irrigation, energy and PV-capacity requirements of Aus, Aman and Boro rice
  under representative Naogaon conditions?
- RQ3. Does a forecast-aware, solar-constrained rolling-horizon scheduler (SA-MPC) reduce irrigation withdrawal
  relative to fixed-interval, continuous-flooding, water-level-triggered (AWD) and rainfall-aware AWD rules
  without increasing modelled water stress, under identical pump/PV constraints?
- RQ4. Does energy-aware scheduling allow a smaller PV array to meet the same water-stress criterion?
- RQ5. Can a grounded explanation layer report the scheduler's decisions without introducing quantities that
  are not in the engine output?

## 3. Hypotheses (falsifiable)
- H1 (rain occurrence): best ML model has Brier skill score (BSS) > 0 vs day-of-year climatology at lead 1,
  pooled over test years 2015–2025. Expectation: skill decays to ~0 by lead 7.
- H2 (irradiance): best ML model has MSE skill > 0 vs both climatology and persistence at lead 1.
- H3 (water): for each season separately, SA-MPC median seasonal pumped volume is lower than AWD's
  (paired over test years, one-sided Wilcoxon signed-rank, α = 0.05), AND median threshold-violation days are not
  more than AWD's + 1 day (non-inferiority margin).
- H4 (capacity): in the Boro season (the limiting season), the minimum PV size that achieves ≤ 2 median
  threshold-violation days is smaller for SA-MPC than for AWD.
- H5 (grounding): the explanation layer's numeric-consistency checker flags 100 % of injected unsupported numbers
  in a synthetic adversarial test set, and template explanations contain 0 unsupported numbers.

Negative or null outcomes are reported as such.

## 4. Data and splits
- Truth weather: NASA POWER daily and hourly (0.5°×0.625° MERRA-2 meteorology; 1° CERES/SYN1deg solar) at
  24.80 N, 88.93 E, 2001–2025. Independent cross-check of rainfall: ERA5 via Open-Meteo. Soil: SoilGrids 2.0.
- Forecast evaluation: rolling origin, test years 2015–2025; train on all earlier years. No tuning on test years.
- Scheduler evaluation: Aus, Aman, Boro seasons of 2015–2025 (11 seasons each); forecasts used are the
  out-of-sample rolling-origin predictions. A perfect-foresight run is reported separately as an upper bound.
- PV sizing by the conventional design method uses training years 2001–2014 only.

## 5. Metrics
Forecast: Brier score, BSS, ROC-AUC (occurrence ≥ 1 mm); MAE, RMSE (amount, irradiance); MSE skill.
Scheduler (per season-year): gross pumped volume (m³ ha⁻¹ and mm), pump electrical energy (kWh), solar
utilisation (pump energy / PV DC energy available), threshold-violation days (end-of-day storage below the stage
minimum), cumulative deficit (mm·d), transpiration deficit (mm, from Ks < 1), runoff over bunds (mm),
seepage+percolation (mm), number of pumping days, unmet planned demand. Energy constraint violations must be 0
by construction; this is verified.

## 6. Strategies (all share the same PV array, pump, well, field and physics)
- CF: continuous flooding, refill to 50 mm whenever ponding < 20 mm.
- FI: fixed interval, refill to 50 mm every 5 days.
- AWD: refill to 50 mm when storage ≤ stage minimum + 10 mm (safe AWD, 15 cm threshold; ponded windows
  early and at flowering).
- AWD-R: AWD, but the refill is reduced by 0.5 × forecast 2-day rainfall and skipped if that covers the need.
- SA-MPC (proposed): daily rolling-horizon LP over 7 days using ML rainfall, irradiance→pumpable-volume
  forecasts, and climatological ET0. The first day's decision is applied.
- ORACLE: SA-MPC with perfect knowledge of future weather (upper bound, never claimed as achievable).

## 7. Verification tests (before evaluation)
FAO-56 worked example; water-balance closure; zero-irradiance → zero pumping; pump hydraulic-energy identity;
monotonicity of pumpable volume in head; LP feasibility/infeasibility reporting; missing-input handling.

## 8. Sensitivity
Groundwater depth/TDH (8, 15, 25 m), seepage–percolation (1.5, 3, 5 mm d⁻¹), wire-to-water efficiency (0.35,
0.45, 0.55), conveyance efficiency (0.7, 0.85, 0.95), PV size (0.4–1.4 × design), rain-forecast weight λ
(0, 0.5, 1), forecast source (climatology, ML, perfect).

## 9. Scope statement
All results are simulation-based. No field measurement, no observed water saving, no yield claim, no
installation guarantee. Gridded data are not station observations; groundwater depths are scenarios.
