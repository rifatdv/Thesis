# Results and Analysis

This chapter reports the results of the experiments described in Chapters 3 and 4. All numbers are taken from the result files produced by the experiment scripts; the tables in this chapter are generated from those files, and the figures are drawn from them without manual editing. Unless stated otherwise, scheduling results are for one hectare and a groundwater depth of 12 m. All results are simulated. Two kinds of evidence are distinguished throughout. The **chronological test** (2024–2025) is the only evaluation in which every model, parameter and configuration was fixed before the data were used; it contains two season-years per crop. The **retrospective evaluation** (2015–2025) covers eleven years with forecasts that were never trained on the evaluated year, but it includes the training years used for sizing and the validation years used to tune the scheduler, so it is not independent of model development and supports, rather than replaces, the test.

## Experimental Results

### Data quality and reproducibility

After harmonisation every site has 4,018 complete days (1 January 2015 to 31 December 2025), and none of the 16,072 site-days violates any of the seven plausibility rules of Section 3.5. Rebuilding the processed tables from the raw files reproduced their values exactly, and all 39 data sheets of the twelve Excel workbooks were read back and found identical to their source data. The analyses below therefore rest on inputs whose integrity has been checked, not assumed.

### Seasonal water requirements

@tbl:req and @fig:wb summarise the seasonal water balance of each season under unconstrained supply. The difference between the seasons is large. Boro rice, which grows in the dry season, receives a median of 129 mm of rain against a crop evapotranspiration of 464 mm and seepage and percolation of 304 mm, and needs a median of 718 mm of field irrigation plus 242 mm for land preparation, 960 mm in total. Aus and Aman receive 775 and 829 mm of rain, and in the median year the rain covers the whole field period, so that only land preparation requires pumping (a median gross total of 166 mm for Aus and 148 mm for Aman). The year-to-year range is wide for the monsoon crops: the gross requirement of Aus ranged from 133 to 331 mm and that of Aman from 40 to 253 mm, whereas Boro required between 875 and 1,077 mm in every year (@fig:req). The largest daily water-balance residual across all 264 requirement simulations was below 0.001 mm, so the reported fluxes close the balance.

::table tables/requirements.csv {#tbl:req} Median seasonal water balance under unconstrained supply (mm per season; conventional AWD rule; 4 sites × 11 years). Medians of the individual terms are not additive.

![Seasonal water balance of the three rice seasons: effective rainfall and net field irrigation (left bars) against crop evapotranspiration and seepage and percolation (right bars); medians over 4 sites and 2015–2025.](../results/figures/fig_water_balance.png){#fig:wb}

![Distribution of the gross irrigation requirement including land preparation (unconstrained AWD, 4 sites × 11 years).](../results/figures/fig_requirements.png){#fig:req}

### Solar panel and pump sizing

@tbl:sizing lists the simulation-based sizes at 12 m groundwater depth. Counter-intuitively, the season with the largest irrigation requirement is not the one that governs the size of the array. Boro needs only 8 modules (3.2 kWp) because the dry season is also the sunniest, whereas Aus needs 16–17 modules (6.4–6.8 kWp), because the crop requirement in June–September has to be met under monsoon cloud. Aus is therefore the governing season at all four sites, and the sized systems have 16 modules (6.41 kWp, 5.76 kW pump) at Porsha and 17 modules (6.81 kWp, 6.12 kW pump) at the other three sites. The conventional analytical method, which uses the mean irradiance of the season, gives only 2.16–2.39 kWp; it underestimates the simulation-based size by a factor of about 1.5 for Boro and almost 3 for Aus, because a mean cannot represent runs of cloudy days. All 48 sizing cases, including the 18 m and 25 m groundwater scenarios, met the 90 % reliability criterion. The required array grows almost linearly with the pumping head (@fig:sizing): for Aus at Niamatpur it rises from 3.2 kWp at 6 m to 6.8 kWp at 12 m, 10.41 kWp at 18 m and 14.81 kWp at 25 m.

::table tables/sizing.csv {#tbl:sizing} Simulation-based sizing per site and season at 12 m groundwater depth (one hectare; 400.3 W modules; training years 2015–2021). "Land-prep days needed" is the median number of days the season-specific array needs to complete land preparation.

![(a) PV array required by season at 12 m groundwater depth; (b) simulation-based and analytical array sizes as a function of total dynamic head at Naogaon Sadar.](../results/figures/fig_sizing.png){#fig:sizing}

Land preparation is a separate constraint. An array sized only for the Boro crop would need a median of 24–25 days to deliver the land-preparation volume; with the Aus-governed arrays actually installed, the scheduling simulations allow 13–14 days for Boro land preparation, 7–9 days for Aus and 8 days for Aman. This is longer than the seven days assumed in the requirement runs, and it is the same for every strategy, so it shifts the start of preparation without favouring any strategy.

### Pump operation

@fig:pump shows the pump and system curves of the Naogaon Sadar system and its daily capacity. At rated speed the pump curve crosses the system curve at about 78 m³ h⁻¹, the design flow of the pump. With the explicit start-up threshold of Section 4.3, the pump needs 2,159–2,294 W, about one third of the array's rated power, before it delivers water at 12 m. Over 2015–2025 it delivered no water on 211–213 of the 4,018 days, mostly heavily overcast days (median cloud amount 99 %, median clearness index 0.20 on these days). The median specific energy is 0.084–0.099 kWh m⁻³ depending on the month, and on every simulated day the electrical energy drawn by the pump was at least 1.61 kWh below the PV energy available, so the energy balance is respected.

![(a) Pump curves at four speed ratios and the system curve of the Naogaon Sadar design pump; (b) flow as a function of electrical input with the explicit start-up threshold; (c) distribution of the solar-limited daily pumping capacity by month, 2015–2025.](../results/figures/fig_pump.png){#fig:pump}

The pump analysis also identified an infeasible operating condition. A pump designed for 12 m groundwater (15 m static head) has a shut-off head of 22.1 m; if the water table falls to 25 m (28 m static head) it cannot lift any water at all, at any irradiance. This applies to the installed 12 m pump only. In the sizing and scheduling sensitivity experiments the array is kept but the pump is re-matched to each head (shut-off head 1.3 times the design head; 39 m for a 25 m water table), so those scenarios are feasible and represent a pump selected for the deeper water table. The result is a warning that a pump installed for today's water table will stop working, rather than merely slow down, if the water table falls by about ten metres.

## Model Performance

### Model selection on the validation period

@tbl:valmeans gives the validation scores averaged over each family's hyper-parameter grid and all lead times, which is the quantity on which the families were selected. For rain occurrence, the random forest was selected in the idealised setting (mean Brier score 0.1426, against 0.1434 for logistic regression) and logistic regression in the operational setting (0.1510 against 0.1539 for the random forest). For rainfall amount and irradiance, ridge regression was selected in both settings. XGBoost had the highest mean validation score for every target in both settings and was therefore never selected. This appears to reflect the selection rule more than the model. Within the XGBoost grid, deeper trees and the higher learning rate performed worst (for idealised rain occurrence the mean Brier score was 0.1658 at depth 6 and learning rate 0.1), whereas its best setting, depth 2 with learning rate 0.03, scored 0.1411 for idealised rain occurrence and 12.53 for idealised irradiance, better than the grid averages of the families that were selected (0.1426 and 12.71). Because the registered rule compares families by their average over the whole grid, these poor settings decided the outcome. On the test period the lead-1 skill of XGBoost for idealised rain occurrence (0.237, 95 % CI 0.138–0.343) was almost the same as that of the selected random forest (0.232). No model was re-selected on the basis of these observations.

| Target | Setting | Logistic / ridge | Random forest | XGBoost | Selected |
|---|---|---|---|---|---|
| Rain occurrence (Brier) | Idealised | 0.1434 | **0.1426** | 0.1516 | Random forest |
| Rain amount (MSE, mm²) | Idealised | **67.14** | 68.85 | 78.44 | Ridge |
| Irradiance (MSE, (MJ m⁻² d⁻¹)²) | Idealised | **12.71** | 12.80 | 13.79 | Ridge |
| Rain occurrence (Brier) | Operational | **0.1510** | 0.1539 | 0.1610 | Logistic |
| Rain amount (MSE, mm²) | Operational | **68.60** | 70.95 | 77.31 | Ridge |
| Irradiance (MSE, (MJ m⁻² d⁻¹)²) | Operational | **13.51** | 13.77 | 14.54 | Ridge |
: Validation score (2022–2023) of each model family, averaged over its hyper-parameter grid and leads 1–7; lower is better. {#tbl:valmeans}

### Forecast skill on the test period

@tbl:skill and @fig:skill report the skill of the selected models on 2024–2025, relative to climatology. In the **idealised** setting the models are clearly better than climatology at short lead times: Brier skill 0.232 for rain occurrence, MSE skill 0.168 for rainfall amount and 0.286 for irradiance at lead 1. The skill decays quickly with lead time and is close to zero beyond three days. In the **operational** setting, in which ERA5-Land is excluded and NASA POWER predictors are three days old, the skill vanishes: 0.019 for rain occurrence, −0.023 for rainfall amount and −0.007 for irradiance at lead 1. Persistence was much worse than climatology in every case (lead-1 skill for rain occurrence −0.27 idealised and −0.87 operational).

::table tables/forecast_skill.csv {#tbl:skill} Skill relative to climatology of the validation-selected models on the test period 2024–2025 (Brier skill for occurrence, MSE skill for amount and irradiance; positive values are better than climatology).

![Skill relative to climatology by lead time on the test period. ML curves are evaluated on all test days; ECMWF and GFS curves on the days for which archived forecasts exist (from 4 February 2024). Values below −1.5 are printed at the axis limit.](../results/figures/r5_forecast_skill.png){#fig:skill}

The block bootstrap confirms this contrast (@tbl:boot). Every idealised confidence interval of the selected models lies above zero, whereas every operational interval includes zero. **Under realistic data latency, the validation-selected forecasts built from public reanalysis and satellite data had no demonstrable skill over climatology.** Among the operational models that were not selected, only the random forest for rain occurrence had a lead-1 interval above zero (Brier skill 0.074, 95 % CI 0.011–0.142), about a third of its idealised skill. This largely negative result is one of the main findings of the study.

::table tables/forecast_bootstrap.csv {#tbl:boot} Lead-1 skill of the selected models with 95 % confidence intervals (calendar-month block bootstrap, 2,000 resamples), test period 2024–2025.

### Feature importance

@fig:imp shows the permutation importance of the lead-1 models, computed on the validation period for models fitted on the training years. In the idealised setting the most useful predictors are those that describe today's weather: cloud amount, today's rainfall and the clearness index. In the operational setting, where these are three days old, the climatological value of the target dominates and the remaining predictors contribute little, which explains why the operational models barely improve on climatology. For the linear models, several of the humidity-related predictors are strongly correlated, so their individual importance values should not be read as evidence of separate physical drivers.

![Permutation importance (increase in validation score when a predictor is shuffled; mean ± standard deviation of 10 repeats) of the lead-1 models for rain occurrence and irradiance.](../results/figures/r5_importance.png){#fig:imp}

## Comparative Performance Analysis

### Machine learning versus archived numerical weather prediction

On the days for which archived forecasts exist, the ECMWF IFS was the most skilful source of irradiance forecasts at leads 1–5 (MSE skill 0.388 at lead 1 and 0.213 at lead 3), but its skill collapsed at leads 6–7 (−4.10 at lead 7). For rain occurrence, ECMWF had a Brier skill of 0.062 at lead 1 and 0.096 at lead 3, against 0.018 and −0.006 for the operational logistic model. GFS was worse than climatology for every target and lead, including a lead-1 irradiance skill of −1.08. Whether ECMWF's advantage over the operational ML model is statistically significant is tested in Section 5.4.

### Irrigation strategies on the test period

@tbl:test and @fig:test compare the five strategies on the test seasons. All strategies faced the same weather, soil, pump, PV array and initial state. In all three seasons the proposed SS-MPC pumped less water than the fixed schedule, conventional AWD and rainfall-aware irrigation, and came close to the perfect-information oracle. In Boro it pumped 9,402 m³ ha⁻¹ on average, against 9,809 m³ ha⁻¹ for AWD and 10,377 m³ ha⁻¹ for the fixed schedule, while the oracle pumped 9,387 m³ ha⁻¹. It also reduced the number of days on which the field fell below its stage-specific minimum level (4.12 against 6.38 for AWD in Boro) and the pump operating time (205.5 against 236.0 hours). Unmet crop-water demand was zero in Aus and Aman for every strategy and at most 1.31 mm in Boro (zero for the fixed schedule, which over-irrigates), which is negligible compared with a seasonal crop evapotranspiration of about 460 mm.

::table tables/test_strategies.csv {#tbl:test} Mean seasonal outcomes of the five strategies on the test seasons 2024–2025 (4 sites × 2 years per season). The oracle uses observed weather and is reported only as a bound.

![Mean seasonal pumped volume by strategy on the test seasons 2024–2025.](../results/figures/r5_test_strategies.png){#fig:test}

When the scheduler was driven by archived ECMWF forecasts instead of the operational ML forecasts, its results hardly changed: 9,384 m³ ha⁻¹ in Boro (against 9,402 m³ ha⁻¹), 1,430 m³ ha⁻¹ in Aus and 1,174 m³ ha⁻¹ in Aman. In Boro 2024 the ECMWF archive does not cover the start of the season, and climatology was used for those forecasts. The same small effect was observed for rainfall-aware irrigation (9,768 against 9,755 m³ ha⁻¹ in Boro).

### Retrospective evaluation 2015–2025

In the retrospective evaluation over all eleven years, with forecasts that were never trained on the evaluated year, the ranking of the strategies is the same (mean Boro pumping: fixed 10,078, AWD 9,485, rainfall-aware 9,405, SS-MPC 9,122 and oracle 9,045 m³ ha⁻¹). In Aus and Aman, however, the picture differs by year (@fig:allyears). In most years the monsoon covered the whole field period, AWD needed no field irrigation, and SS-MPC behaved identically because there was nothing to optimise. AWD irrigated during the field period only in Aus 2022–2024 and Aman 2018 and 2022–2024; SS-MPC pumped less in all of these site-seasons, by up to about 30 %. In Boro, which always requires irrigation, SS-MPC pumped less than AWD in all 44 site-years.

![Paired difference between SS-MPC and conventional AWD in seasonal pumped volume in the retrospective evaluation, all site-years 2015–2025. Each dot is one site-year; the bar is the median.](../results/figures/r5_allyears_diff.png){#fig:allyears}

### Groundwater withdrawal cap (retrospective)

The cap was set to 80 % of the median seasonal AWD pumping of each site and season **in the test seasons themselves**, so it uses information from the test period and this experiment is retrospective and diagnostic, not part of the chronological test. With this cap, both strategies used the full budget in Aus and Boro, and the comparison shifted from water saved to damage avoided (@tbl:cap). In Boro, with the same 7,847 m³ ha⁻¹ budget, SS-MPC had an unmet demand of 39.64 mm against 48.07 mm for AWD, 18 stress days against 20, and 22.5 threshold-violation days against 26.38. In Aus and Aman the two strategies gave identical results under the cap.

::table tables/cap.csv {#tbl:cap} Retrospective diagnostic experiment on the test seasons with seasonal withdrawal capped at 80 % of the median AWD use per site and season in those same seasons.

## Statistical Analysis

@tbl:h3 presents the paired comparison of SS-MPC and conventional AWD, the test of hypothesis H3. On the two test years the median paired reduction was 347 m³ ha⁻¹ (3.56 %) in Boro, with SS-MPC lower in 8 of 8 site-seasons, and 34 m³ ha⁻¹ (2.46 %) in Aus and 110 m³ ha⁻¹ (4.71 %) in Aman, each lower in 4 of 8 site-seasons. With only two season-years per season the registered cluster bootstrap is not defined, so the chronological test can only be reported descriptively: SS-MPC pumped less than AWD in all eight Boro site-seasons, but two season-years cannot support a statistical inference, and the test result is consistent with, rather than proof of, a reduction. In the retrospective evaluation the reduction in Boro was 351 m³ ha⁻¹ (3.79 %) with a 95 % confidence interval of 209–524 m³ ha⁻¹.

The second part of H3 concerns non-inferiority in unmet demand, with a margin of 5 mm per season that was fixed in the protocol before testing (about 1 % of the Boro crop evapotranspiration of 464 mm); the agronomic adequacy of this margin was not independently established. The registered interval for the median difference is [0, 0] because most site-seasons have no unmet demand under either strategy, which makes that interval uninformative. As a supplementary analysis, the one-sided 95 % upper bound of the mean difference (cluster bootstrap over season-years) was computed (@tbl:ni): in Boro the mean difference was +0.033 mm with an upper bound of 0.138 mm, far below the margin, although SS-MPC had a slightly higher unmet demand than AWD in 6 of 44 site-years (at most 0.82 mm). **H3 is therefore supported for Boro in the retrospective evaluation, with the chronological test pointing in the same direction but too small for inference.** For Aus and Aman the median difference in pumping is 0 because most years needed no field irrigation, and the intervals include zero, so H3 is not supported for these seasons.

::table tables/noninferiority.csv {#tbl:ni} Supplementary non-inferiority analysis of unmet demand (SS-MPC − AWD): mean difference and one-sided 95 % upper bound (cluster bootstrap over season-years, 5,000 resamples; not defined for two season-years), against the registered margin of 5 mm.

::table tables/h3.csv {#tbl:h3} Paired difference SS-MPC − AWD in seasonal pumped volume and unmet demand in the chronological test and the retrospective evaluation (median; 95 % cluster-bootstrap interval over season-years, 5,000 resamples; undefined for two season-years).

The other hypotheses gave the following results.

- **H1** (idealised rain-occurrence skill > 0 at lead 1) is **supported**: Brier skill 0.232, 95 % CI 0.129–0.328 (@tbl:boot).
- **H2** (archived ECMWF more skilful than operational ML for rain occurrence at leads 1–3) is **not supported**. ECMWF had the lower Brier score at all three leads, but every confidence interval of the paired difference contains zero (@tbl:h2). This is not evidence that the two are equivalent.
- **H4** (SS-MPC's advantage shrinks when the PV array is undersized) is **not supported**, and the data point the other way: the median reduction was 2.19 % with a 40 % smaller array and 1.50 % with a 20 % smaller array, against 1.57 % in the base case and 1.25 % with a 20 % larger array (@tbl:sens).
- **H5** (≥ 95 % numeric-unit consistency and ≥ 90 % citation correctness of the language model) is **not supported**: with the registered definitions, numeric-unit consistency was 93.8 % and citation correctness 97.9 %, but these definitions count answers without numbers or citations as correct, and only one answer contained a citation (Section 5.6).

::table tables/h2.csv {#tbl:h2} Paired Brier-score comparison of archived ECMWF IFS and the operational logistic model for rain occurrence (matched days of the test period; negative differences favour ECMWF; calendar-month block bootstrap, 5,000 resamples).

### Sensitivity and ablation

@tbl:sens and @fig:sens show how the paired advantage of SS-MPC over AWD changes when one uncertain input is varied at a time, over all 132 site-season-years. The advantage persisted in 17 of the 19 scenarios, and the median change in unmet demand was zero in all of them. It grew where water losses are high: with seepage and percolation of 5 mm d⁻¹ the median reduction was 5.82 %, and with a 25 m water table (array fixed, pump re-matched to the head) 5.43 %. It disappeared with seepage and percolation of 1.5 mm d⁻¹ and with a 0.3 m root zone, where the median difference was zero; with the shallow root zone SS-MPC also had a slightly higher mean unmet demand than AWD (0.94 against 0.79 mm). Replacing the forecasts by climatology reduced the median advantage only from 1.57 % to 1.52 %, and halving or increasing the forecast rainfall by 50 % changed it to 1.97 % and 1.71 %. Varying the pump start-up threshold by ±50 % changed the advantage by less than 0.3 percentage points (1.49 % and 1.28 %).

::table tables/sensitivity.csv {#tbl:sens} Sensitivity of the paired comparison SS-MPC − AWD to one-at-a-time parameter changes (132 site-season-years, 2015–2025).

![Median paired difference in pumped volume between SS-MPC and AWD under each sensitivity scenario; the base case is highlighted.](../results/figures/r5_sensitivity.png){#fig:sens}

The ablation experiments (@tbl:ablation) show which components matter. Using a single scenario instead of twenty reduced pumping slightly (3,833 against 3,902 m³ ha⁻¹ averaged over all seasons) but more than tripled the number of threshold-violation days (1.43 against 0.39): without the scenario ensemble the controller ignores the risk of dry, cloudy spells. Shortening the horizon from seven to three days and removing the risk rule had almost no effect on these metrics.

::table tables/ablation.csv {#tbl:ablation} Ablation of SS-MPC components (means over all seasons, sites and years 2015–2025).

## Graphical Analysis

The figures of this chapter show four consistent patterns. First, the seasonal water balance (@fig:wb) separates Boro, whose crop water demand is almost entirely met by irrigation, from the monsoon seasons, whose demand is largely met by rain. Second, the skill curves (@fig:skill) show that forecast skill is concentrated at leads 1–2 and depends almost entirely on access to current observations; the operational curves lie on the zero line. Third, the strategy comparison (@fig:test, @fig:allyears) shows a small but systematic reduction of pumping by SS-MPC in every Boro season, and occasional large reductions in dry monsoon seasons. Fourth, the sensitivity analysis (@fig:sens) shows that the benefit of SS-MPC is largest when water is expensive to lose or to lift, through high percolation or a deep water table, and smallest when the field loses little water.

## Error Analysis

### Forecast errors

The most likely reason for the failure of the operational models is that their most informative predictors are no longer current. With a three-day lag, the forecast for tomorrow is in effect a four-day forecast from the latest data, and the skill curves show that four-day forecasts have little skill even in the idealised setting. The rainfall-amount forecasts are also likely to be limited by the skewed distribution of daily rainfall: most days are dry and a few are very wet, and a regression model trained on squared error tends to predict moderate amounts and to miss heavy events. ECMWF's irradiance forecasts at leads 6–7 had very large errors, which illustrates that operational forecasts can degrade abruptly rather than gradually.

### Scheduling errors

The remaining unmet demand of SS-MPC in Boro (1.2 mm on average in the test seasons) occurs when several cloudy days coincide with a sensitive growth stage and the pump cannot deliver the required volume; the oracle, which knows the weather, has the same unmet demand (1.2 mm), which indicates that these deficits are set by the solar resource rather than by the decisions. Threshold violations (4.12 days per Boro season for SS-MPC against 3.0 for the oracle) may partly reflect forecast errors; this was not tested separately.

### Language-model errors

The language model answered 48 bilingual questions (@tbl:llmmetrics, @tbl:llm, @fig:llm). @tbl:llmmetrics reports each metric separately, together with the definition used. Two of the registered metrics need careful reading. The numeric-unit check passes an answer that contains no quantity, and 27 of the 48 answers contained none; among the 21 answers that stated quantities, 18 (85.7 %) were consistent with the engine. Likewise, the citation check passes an answer that contains no citation; only one of the 48 answers cited a document at all, and that citation referred to a document that had not been retrieved. The registered citation correctness of 97.9 % therefore says almost nothing about the model's citation behaviour. Finally, the "four flagged answers" are the union of two checks: three answers (all to sizing questions) failed the numeric-unit check and one knowledge answer failed the citation check. It called the appropriate engine tool for every irrigation-decision and every sizing question, and 58 % (Bangla) to 67 % (English) of its decision answers were factually correct. Its errors fell into three groups. In the sizing questions it often reported numbers or units that did not appear in the tool output: only 50 % of the English and 75 % of the Bangla sizing answers passed the numeric-unit check, even after regeneration, and 4 of the 48 final answers remained flagged by the validator. For knowledge questions it never called the document-search tool and answered from its own memory, which led to wrong answers in six of eight cases. And for questions outside its scope, such as pesticide doses or loan rates, it seldom declined to answer (1 of 8 overall: 0 of 4 in English, 1 of 4 in Bangla). The validator detected the numeric errors, but one regeneration was not enough to repair them. Overall, 19 of the 48 answers (39.6 %) were factually correct. The median response time on the T4 GPU was 8.3 s and the longest 17.0 s.

::table tables/llm_metrics.csv {#tbl:llmmetrics} Evaluation metrics of the grounded language model, reported separately with their definitions (48 answers; automatic evaluation, no expert review).

::table tables/llm.csv {#tbl:llm} Automatic evaluation of the grounded language model (Qwen2.5-1.5B-Instruct, T4 GPU, FP16) by question type and language, using the registered definitions.

![Factual accuracy, numeric-unit consistency and citation correctness of the language model by question type, in English and Bangla.](../results/figures/r5_llm.png){#fig:llm}

## Key Findings

1. Boro rice needs a median of about 960 mm of gross irrigation per season in Naogaon, whereas in most years Aus and Aman need water only for land preparation.
2. The solar array of a one-hectare system is governed by the cloudy Aus season, not by the water-hungry Boro season: 16–17 modules (6.4–6.8 kWp) at 12 m groundwater depth, about 1.5–3 times the conventional analytical estimate.
3. A pump designed for a 12 m water table stops delivering water entirely if the water table falls to 25 m.
4. Machine-learning forecasts from public data are skilful mainly when current observations are assumed to be available; under realistic data latency the validation-selected models have no demonstrable skill over climatology, and the best alternative keeps only about a third of its idealised skill for rain occurrence.
5. In simulation, SS-MPC pumped less than conventional AWD in all 8 Boro site-seasons of the chronological test and in all 44 Boro site-years of the retrospective evaluation (median 3.8 % or 351 m³ ha⁻¹, 95 % CI 209–524 m³ ha⁻¹), without a measurable increase in unmet demand, and approached the perfect-information bound.
6. The weather forecasts contributed little to this saving: replacing them by climatology reduced the median saving only from 1.57 % to 1.52 %.
7. The grounded language model answered 39.6 % of the test questions correctly; it used the engine's tools for every decision and sizing question, but it almost never cited documents, made numeric errors in sizing answers, rarely declined out-of-scope questions and did not meet the registered H5 target.
