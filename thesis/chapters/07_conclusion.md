# Conclusion and Future Work

## Research Summary

This thesis set out to develop and evaluate a hardware-free, data-driven framework for solar-powered irrigation of Aus, Aman and Boro rice in Naogaon, Bangladesh. Public datasets for 2015–2025 were acquired for four sites spanning the district's physiographic gradient, verified, harmonised and frozen with checksums. Machine-learning models were trained to forecast rain occurrence, rainfall amount and daily irradiance under idealised and realistic data latency and were compared with archived ECMWF and GFS forecasts. FAO-56 crop-water methods, a two-storage paddy water balance, an hourly photovoltaic model and a variable-speed pump model were combined to quantify seasonal requirements and to size solar pumping systems. An original scenario-based, solar-constrained stochastic model predictive controller (SS-MPC) was designed and compared with three established irrigation strategies under identical conditions on a frozen test period and over all eleven years, with sensitivity, ablation and groundwater-cap experiments. Finally, an open-weight language model was connected to the engine through structured tools and document retrieval, and its answers were checked automatically for numeric, unit and citation errors in English and Bangla. All experiments are reproducible from the code, the frozen data and twelve executable notebooks, and every deviation from the registered protocol is documented.

## Achievement of Objectives

@tbl:objectives assesses each objective of Section 1.4 against the evidence of Chapter 5.

| Objective | Status | Evidence |
|---|---|---|
| 1. Acquire, verify and harmonise data for 2015–2025 | Achieved | 4 sites × 4,018 complete days; 0 plausibility violations; frozen SHA-256 manifest; data reproducible from raw files; 12 verified Excel workbooks. SMAP, BWDB and BMDA data were unavailable. |
| 2. Develop and evaluate forecasting models under idealised and realistic latency, compared with NWP | Achieved (largely negative result) | Idealised lead-1 skill 0.232 (rain occurrence) and 0.286 (irradiance); validation-selected operational models without demonstrable skill; matched comparison with ECMWF and GFS. |
| 3. Quantify water, energy, pump and PV requirements per season | Achieved | Median Boro requirement 960 mm per season; arrays of 16–17 modules (6.4–6.8 kWp) governed by Aus; pump infeasibility at 25 m identified. |
| 4. Design an original scheduler and compare it with established strategies | Achieved | SS-MPC pumped less than AWD in all 44 Boro site-years (median 351 m³ ha⁻¹, 95 % CI 209–524) without increasing unmet demand; no significant effect in Aus and Aman. |
| 5. Analyse sensitivity to uncertain parameters | Achieved | 19 sensitivity scenarios, ablation and groundwater-cap experiments; advantage persisted in 17 of 19 scenarios. |
| 6. Implement and evaluate a grounded bilingual advisory layer | Partly achieved | Implemented with tools, retrieval and validator; citation correctness 97.9 %, but numeric-unit consistency 93.8 % (target 95 %) and weak abstention. |
: Achievement of the research objectives. {#tbl:objectives}

The five research questions can be answered as follows. **RQ1:** forecasts from public data are skilful at short lead times only when current observations are assumed to be available; under realistic latency the selected models were not better than climatology, and archived ECMWF forecasts were more skilful for irradiance but not significantly more skilful for rain occurrence. **RQ2:** Boro requires about 960 mm of gross irrigation per season, Aus and Aman usually only land preparation; a one-hectare solar pump needs 16–17 modules at 12 m groundwater depth, governed by the cloudy Aus season. **RQ3:** SS-MPC reduces withdrawal relative to AWD in Boro without increasing unmet demand, but not in the typical monsoon year. **RQ4:** the advantage of SS-MPC is largest with high percolation and deep water tables and smallest with low percolation and shallow root zones; it depends little on forecast quality or the pump start-up threshold. **RQ5:** a small grounded language model can explain engine decisions with correct citations, but it did not meet the registered target for numeric correctness.

## Conclusion

The central conclusion of this thesis is that a solar pump in Naogaon can be operated more efficiently by planning irrigation over several days with explicit attention to the solar-energy budget and the water stored in the field, and that this benefit does not depend on accurate weather forecasts. Over eleven years, the proposed SS-MPC withdrew less groundwater than conventional AWD in every Boro season, by a median of 3.8 %, and about 9.5 % less than a fixed schedule, without increasing crop water stress, and came within 1 % of a controller with perfect knowledge of the weather. A second conclusion concerns forecasting: machine-learning models trained on freely available reanalysis and satellite data lose most of their skill once the actual publication delays of the data are respected, so claims of forecast skill in this field should always state which data would have been available at decision time. A third conclusion concerns design: a solar pump for rice in this region should be sized for the cloudy monsoon season with an hourly simulation, not for the dry season with a mean-irradiance formula, and its pump should be chosen with a margin for a falling water table. Finally, a language model can make the engine's decisions accessible in Bangla and English, but only together with a validator that checks every number it produces.

These conclusions are drawn from simulations driven by gridded data and have not been confirmed in the field. They are strongest for the Boro season, where every comparison points the same way, and weakest for the language model, whose evaluation was automatic and small.

## Recommendations

1. **For irrigation practice:** where AWD is already used for Boro, irrigation volumes should be planned over the coming week and adapted to the expected solar capacity, rather than always refilling to the same target; the largest benefits are expected where percolation is high and the water table is deep.
2. **For system design:** solar pumps for one hectare of rice in Naogaon should be sized with an hourly simulation of the cloudiest season (Aus), and pumps should be specified with a shut-off head well above the expected future static lift.
3. **For data providers and agencies:** public access to groundwater observations (BWDB, BMDA) and to near-real-time rainfall and soil-moisture products would make forecasting and groundwater-aware scheduling far more reliable than the reanalysis-based approach that was possible here.
4. **For advisory services:** language-model advice should be deployed only with a numeric-unit validator, a safe fallback that replaces any answer that remains invalid with the engine's own output, an explicit refusal policy for questions outside the system's scope, and evaluation by agricultural experts.

## Future Research Directions

- **Field validation.** The most important next step is to compare the simulated water balance, pump output and scheduling decisions with measurements from solar-pump-irrigated fields in Naogaon, including water-level tubes and pump flow meters.
- **Operational forecasts.** Operational NWP or near-real-time satellite rainfall (for example IMERG, which NASA POWER now serves) should replace reanalysis predictors, with a longer archive than the two years available here.
- **Groundwater coupling.** Coupling the scheduler to a groundwater model would allow withdrawal limits to be derived from aquifer sustainability rather than set as a scenario, and would account for the recharge from percolation.
- **Yield and economics.** Adding a crop-yield model and the costs of PV, pumps and water would allow the trade-offs between water saving, yield risk and investment to be optimised.
- **Multiple fields and staggering.** Extending the controller to share one pump between several fields would address the land-preparation bottleneck identified in Chapter 5.
- **Advisory layer.** Larger or fine-tuned language models, a template fallback for invalid answers, retrieval that is triggered automatically for knowledge questions, and evaluation by extension officers and farmers are needed before the advisory layer can be used in practice. The mobile application foreseen for the project should be developed only after these improvements and after approval of this thesis.
