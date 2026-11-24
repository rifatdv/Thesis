# Conclusion and Future Work

## Conclusions

This thesis developed *Solar Intelligence*, a hardware-free, reproducible decision support and simulation framework for solar-powered irrigation of Aus, Aman and Boro rice in Naogaon, Bangladesh, and tested it against out-of-sample historical data from 2015–2025. The main conclusions follow, each within the stated simulation-only scope.

1. **Forecasting.** Machine-learning models trained on public gridded data at a single point provide clearly skilful one-day forecasts of rain occurrence (Brier skill 0.28), rain amount (MSE skill 0.34) and daily irradiance (MSE skill 0.34 against climatology and 0.32 against persistence). Skill largely disappears beyond two to three days.
2. **Water requirements and sizing.** Under the modelled conditions, Boro requires about 890 mm of gross pumping per season under AWD, including about 190 mm for land preparation. Aus requires about 360 mm and Aman essentially only land-preparation water. A conventional peak-month design gives 3.38 kWp ha⁻¹ at a 20 m head, but this design leaves recurrent stress at land preparation and at the onset of flowering; about 10–20 % more capacity is needed.
3. **Scheduling.** The proposed solar-aware model predictive controller reduced modelled pumping and pump energy relative to AWD by 10.9 % in Aus and 7.4 % in Boro, consistently across years and with the same median violation days. Its advantage grows with array size. Non-inferiority of stress in Boro was not statistically established, there was no significant saving in Aman, and a capacity reduction was not demonstrated.
4. **Forecast value.** The benefit comes from energy-aware optimisation, the climatological terminal buffer and rain anticipation, not from the accuracy of the ML forecasts. Climatological and perfect forecasts give nearly the same result. An offline, climatology-driven version of the scheduler is therefore viable.
5. **Transparency.** The scheduler reports energy- and cap-limited shortfalls explicitly. The grounded explanation layer produced no unsupported numbers in 6,600 bilingual explanations and detected 99.6 % of injected false numbers; the undetected cases were collisions with other legitimate values.

The original contributions are the integrated and openly reproducible framework; the SA-MPC formulation for bunded paddy fields under a daily PV-energy budget, with its sequent-peak terminal buffer and explicit deficit reporting; the season-by-season evidence, including negative results; and the demonstration that, for this decision problem, forecast skill does not translate into decision value.

## Recommendations for future work

1. **Field validation.** Instrument farmer fields under solar pumps in Naogaon with water-level tubes, flow meters and PV loggers. Compare advisory-guided and farmer-practice schedules over at least two Boro seasons, measuring water use, yield and the frequency of advisory deviations.
2. **Site data.** Replace scenarios with measured groundwater depths, pump curves, seepage and percolation, and transplanting dates. Validate the gridded weather against Bangladesh Meteorological Department stations, and bias-correct irradiance against recent observations.
3. **Rain-aware land preparation**, especially for Aman, using one-day rain forecasts.
4. **Risk-aware scheduling.** Use chance-constrained or scenario-based MPC to trade the storage buffer against losses explicitly, and use numerical weather prediction forecasts to test whether multi-day skill changes decision value.
5. **Sizing.** Develop a simulation-based sizing method that accounts for land preparation, minimum load, clipping and irradiance trends, and compare it with the conventional method across Naogaon's agro-ecological zones.
6. **Language layer.** Evaluate a generative LLM behind the existing number checker on a documented bilingual test set. Use human expert reviewers, add unit- and quantity-aware checking, and measure the rate at which the model correctly abstains when information is missing.
7. **Mobile application.** Implement the validated engine in an Android application with Bangla and English interfaces. It should work offline with climatology and on-device optimisation, and online with forecasts, clearly indicating data freshness. Numerical parity with the research engine must be verified before release.

