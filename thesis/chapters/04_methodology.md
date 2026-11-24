# Methodology

## Framework overview

@fig:framework shows the Solar Intelligence framework in four layers. Public **data** feed a set of **physical and statistical models**: forecasts, ET₀ and crop coefficients, paddy water balance, PV output and pump delivery. These drive a **decision engine**, either the proposed SA-MPC or a baseline rule, under identical physics. The engine produces **outputs**: the daily irrigation action with reasons and flags, a grounded explanation, performance metrics and statistical tests. The framework is implemented in Python using NumPy, SciPy, pandas, scikit-learn, XGBoost and pvlib [@harris2020numpy; @virtanen2020scipy; @pedregosa2011sklearn; @chen2016xgboost; @holmgren2018pvlib]. Linear programmes are solved with HiGHS [@huangfu2018highs]. The module that implements each equation is named in the text.

![The Solar Intelligence framework: data, models, decision engine and outputs. Dashed arrows indicate that baselines use the same physical models.](../results/figures/fig_framework.png){#fig:framework}

## Reference and crop evapotranspiration

Daily reference evapotranspiration is computed with the FAO-56 Penman–Monteith equation [@allen1998fao56] (module `et0.py`):

$$ET_0 = \frac{0.408\,\Delta\,(R_n - G) + \gamma\,\frac{900}{T + 273}\,u_2\,(e_s - e_a)}{\Delta + \gamma\,(1 + 0.34\,u_2)}$$ {#eq:pm}

Here $R_n$ is net radiation (MJ m⁻² d⁻¹), computed from POWER all-sky irradiance with the FAO-56 net shortwave and net longwave formulae. $G = 0$ for daily steps. $T$ is the mean of the daily maximum and minimum temperatures (°C) and $u_2$ is the wind speed at 2 m (m s⁻¹). The saturation vapour pressure $e_s$ is the mean of the values at the daily extremes. The actual vapour pressure $e_a$ is obtained from the dew point (FAO-56 Eq. 14), and the psychrometric constant $\gamma$ uses the POWER surface pressure. The implementation reproduces FAO-56 Example 18 (Brussels, 6 July), giving 3.88 mm d⁻¹ against the published 3.9 mm d⁻¹; this is an automated test.

Crop evapotranspiration is

$$ET_{c,t} = K_{s,t}\,K_{c,t}\,ET_{0,t}$$ {#eq:etc}

where $K_{c,t}$ follows the FAO-56 piecewise-linear curve for rice. It uses $K_{c,ini} = 1.05$, $K_{c,mid} = 1.20$ and $K_{c,end} = 0.75$ (within the tabulated range of 0.90–0.60), with stage lengths in the FAO-56 rice proportions (30/30/60/30) rescaled to each season's field duration. $K_{s,t}$ is the water-stress coefficient defined in the next section.

## Paddy-field water balance

### State variable

A bunded, puddled field is represented by one state variable: the water storage $S$ (mm) relative to the saturated soil surface (module `paddy.py`). For $S \ge 0$ the field is ponded to a depth $S$. For $S < 0$ the ponded water has gone and a perched water table lies below the surface at depth

$$d = -\frac{S}{\phi_d}$$ {#eq:wt}

where $\phi_d$ is the drainable porosity (0.155 from SoilGrids, Chapter 3). The safe-AWD threshold of a 15 cm water-table depth therefore corresponds to a storage of $-\phi_d \times 150 \approx -23$ mm. This representation allows a single linear balance to describe both ponded and drained conditions. It also makes the AWD threshold a linear constraint, which the optimisation in Section 4.8 exploits.

### Daily balance

The daily update is

$$S_{t+1} = \min\left(S_t + P_t + I_t - ET_{c,t} - SP(S_t),\; H_b\right)$$ {#eq:wb}

where $P_t$ is rainfall, $I_t$ is net irrigation reaching the field (all in mm d⁻¹) and $H_b = 150$ mm is the bund height. The excess above $H_b$ is overflow (runoff). Seepage and percolation are $SP(S) = SP_0$ when ponded ($S \ge 0$) and $SP(S) = r_{sp}\,SP_0$ when the water table is below the surface. The base values are $SP_0 = 3$ mm d⁻¹ and $r_{sp} = 0.5$; the reduction reflects the loss of hydraulic head when the field is not ponded. Both values are assumptions; $SP_0$ is varied between 1.5 and 5 mm d⁻¹ in the sensitivity analysis.

The stress coefficient is 1 while the perched water table lies within the effective root zone ($Z_r = 400$ mm). Below that it decreases linearly to zero at the wilting point, by analogy with the FAO-56 soil-water stress function:

$$K_s = \min\left(1,\; \max\left(0,\; \frac{S - S_{wp}}{S_{ks} - S_{wp}}\right)\right)$$ {#eq:ks}

with $S_{ks} = -\phi_d Z_r$ and $S_{wp} = S_{ks} - (\theta_{fc} - \theta_{wp})\,Z_r$. Losses are curtailed proportionally if they would draw storage below $S_{wp}$. Mass conservation holds exactly: the change in storage equals rainfall plus irrigation minus ETc, S+P and overflow. This is verified by automated tests for a range of states and inputs.

### Stage-dependent minimum storage

Following safe-AWD practice [@bouman2007water], the lowest acceptable end-of-day storage $S_{min,t}$ depends on the days after transplanting (DAT). It is $0$ mm (ponded) during the first 14 DAT and in a flowering window from 37 to 23 days before harvest. Otherwise it is $-\phi_d \times 150$ mm (water table at 15 cm), and it is unrestricted ($-\infty$) in the final 14 days, when the field is drained before harvest. A **threshold-violation day** is a field day on which end-of-day storage is below $S_{min,t}$. The **cumulative deficit** is $\sum_t \max(0, S_{min,t} - S_t)$ (mm·d), and the **ET deficit** is $\sum_t (1 - K_{s,t})\,K_{c,t}\,ET_{0,t}$ (mm). Violation days measure departure from the agronomic target. The ET deficit measures modelled transpiration loss.

### Land preparation

Each season starts with a ten-day land-preparation period. The initial storage is the saturation deficit of a 300 mm puddled layer, $-(n - \theta_0)\times 300$ mm, where $n$ is porosity and $\theta_0$ is the initial moisture (@tbl:calendar). During this period every strategy uses the same rule: pump the full PV-limited capacity until 50 mm of ponding is reached. Land preparation is therefore part of the water and energy budget but not of the strategy comparison.

## Photovoltaic model

Hourly PV output per kWp installed is computed with pvlib (module `pv_pump.py`). The steps are: solar position at the mid-point of each UTC hour; Erbs decomposition of global horizontal irradiance into direct and diffuse components [@erbs1982]; Perez transposition onto a south-facing array tilted at 24° (about the site latitude) with an albedo of 0.2 [@perez1990]; the Faiman module-temperature model [@faiman2008]; and the PVWatts DC model [@dobos2014pvwatts]:

$$P_{dc} = P_{STC}\,\frac{G_{poa}}{1000}\,\left[1 + \gamma_p\,(T_c - 25)\right]\,\eta_{dc}$$ {#eq:pv}

with $\gamma_p = -0.0047$ K⁻¹ (PVWatts "standard" module) and a combined DC derate $\eta_{dc} = 0.91$ for soiling, mismatch, wiring, nameplate and light-induced degradation. There is no inverter: a DC or VFD pump controller is represented separately, so losses are not counted twice.

## Solar pump model

The pump is a direct-coupled, battery-less motor–pump set with a controller of efficiency $\eta_{ctrl} = 0.95$. Its rated electrical input power is $P_r = 0.8\,P_{STC}$, a typical array-to-pump oversizing. Below a minimum load of $x_{min} = 25\,\%$ of rated power the pump cannot overcome the head and delivers no water:

$$P_{in} = \min\left(\eta_{ctrl}\,P_{dc},\; P_r\right)\ \text{if}\ \eta_{ctrl}P_{dc} \ge x_{min}P_r,\ \text{else}\ 0$$ {#eq:pin}

$$Q = \frac{\eta_{ww}\,P_{in}}{\rho\,g\,H}, \qquad H = d_{gw} + s + h_f$$ {#eq:q}

Here $Q$ is the flow (m³ s⁻¹), $\eta_{ww}$ the wire-to-water efficiency (0.45 base), $\rho = 1000$ kg m⁻³, and $g = 9.80665$ m s⁻². The total dynamic head $H$ is the sum of the static groundwater depth $d_{gw}$, the drawdown $s$ (3 m) and the friction losses $h_f$ (2 m). Because site measurements were not available, $d_{gw}$ is a scenario: 15 m in the base case, and 8, 20 and 25 m in the sensitivity analysis. Summing $Q$ over the hours of a local day gives the **PV-limited pumpable volume** $V_{max,t}$ (m³ d⁻¹), which is the physical upper bound on delivery for every strategy. A gross pumped volume $V$ (m³) over a command area $A$ (m²) with conveyance and application efficiency $\eta_{conv}$ (0.85 base) gives a net field depth

$$I = \frac{1000\,\eta_{conv}\,V}{A}$$ {#eq:depth}

in mm. Automated tests verify the hydraulic identity $\eta_{ww}E_{in} = \rho g H V$ and check that zero irradiance yields zero flow, that flow decreases monotonically with head, and that the minimum-load threshold is respected.

## Conventional PV sizing

The array is first sized by a conventional peak-demand method using **training years only** (2001–2014). For the season of interest, the daily gross demand without rainfall credit, $K_c\,ET_0 + SP_0$, is averaged over the training years, and its 30-day moving average is maximised to give the design net demand $D$ (mm d⁻¹) and the design volume $V_d = D\,A / (1000\,\eta_{conv})$. The array size is

$$P_{STC} = \frac{\rho\,g\,H\,V_d}{3.6\times10^{6}\;\eta_{ww}\,\eta_{ctrl}\;Y_{dc}}$$ {#eq:size}

where $Y_{dc}$ (kWh kWp⁻¹ d⁻¹) is the mean modelled DC yield over the same 30-day window. The system is designed for Boro, the most demanding season (Chapter 5), and the same array is used in all seasons. The method ignores the minimum-load threshold, the power clipping at $P_r$, land preparation and day-to-day variability. The simulations measure the consequences of these omissions.

## Weather forecasting

### Targets, predictors and models

Forecasts are issued at the end of day $t$ for days $t+1, \ldots, t+7$ (module `forecast.py`). There are three targets:

- rain occurrence ($\ge 1$ mm), a probability;
- rain amount (mm);
- daily all-sky irradiance (MJ m⁻² d⁻¹).

The 33 predictors use only information available at issue time:

- rainfall on the day and lagged by up to two days, rolling sums over 3, 7, 14 and 30 days, and the 7-day wet-day count;
- irradiance, clearness index and their recent means, and clear-sky irradiance;
- temperatures, dew point, dew-point depression and diurnal range;
- relative humidity, wind, surface pressure and its 1- and 3-day changes, specific humidity and its 3-day change, and cloud amount;
- the seasonal cycle (sine and cosine of day of year);
- the climatological values of all three targets for the target date.

A separate model is fitted for each lead time (direct strategy). The models are logistic regression (occurrence only), random forest [@breiman2001rf] with 200 trees and a minimum leaf size of 10, and XGBoost [@chen2016xgboost] with 300 trees, depth 4, learning rate 0.05 and subsampling of 0.8. These hyper-parameters were fixed in advance and were not tuned on test data. The reference forecasts are day-of-year climatology, computed from training years with a ±15-day circular window, and, for irradiance, persistence.

### Rolling-origin evaluation

For each test year $Y$ from 2015 to 2025, models are trained on all issue days whose *target* date falls before 1 January of $Y$, and they then predict every issue day in $Y$ [@tashman2000; @bergmeir2012cv]. This produces about 4,000 out-of-sample forecasts per lead time and target. Rain occurrence is scored with the Brier score $BS = \frac{1}{N}\sum (p_i - o_i)^2$ [@brier1950] and the area under the ROC curve. Rain amount and irradiance are scored with MAE and RMSE. Skill relative to a reference forecast is

$$SS = 1 - \frac{\mathrm{score}_{model}}{\mathrm{score}_{ref}}$$ {#eq:skill}

using the Brier score or the MSE as appropriate [@wilks2011; @gneiting2007scoring]. Uncertainty in lead-1 skill is estimated with a bootstrap that resamples whole test years (2,000 replicates).

### From irradiance forecasts to pumpable-volume forecasts

The scheduler needs forecasts of $V_{max}$, not of irradiance. For each test year, a monotone (isotonic) regression from daily irradiance to modelled $V_{max}$ per kWp is fitted on training years. It is then applied to the irradiance forecasts. Because flow and pump rating both scale with $P_{STC}$, $V_{max}$ scales exactly with array size. ET₀ for future days is taken from the training-year climatology.

## Proposed scheduler: solar-aware model predictive control (SA-MPC)

### Optimisation problem

At the start of each field day $t$, SA-MPC solves a linear programme over a horizon of $H = 7$ days ($k = 0, \ldots, 6$) using only information available then: the current storage $S_t$, the forecasts issued on day $t-1$ and the crop calendar (module `scheduler.py`). The decision variables are the gross pumped volumes $v_k \ge 0$ (m³), the storages $S_k$, the shortfalls below the stage minimum $u_k \ge 0$ and the overflow $o_k \ge 0$. The problem is

$$\min \sum_{k=0}^{H-1} \left( w_v\,\frac{1000\,v_k}{A} + w_{u,k}\,u_k + w_o\,o_k \right)$$ {#eq:obj}

subject to, for each $k$:

$$S_k = S_{k-1} + c\,v_k + \lambda\,\hat P_k - K_{c,k}\,\widehat{ET}_{0,k} - SP_k - o_k$$ {#eq:lpwb}

$$S_{k-1} + c\,v_k \le S_{target}, \qquad S_k \le H_b, \qquad S_k + u_k \ge S_{min,k} + m$$ {#eq:lpcons}

$$0 \le v_k \le \beta\,\hat V_{max,k}, \qquad \sum_k v_k \le V_{cap} - V_{used}$$ {#eq:lpenergy}

Here $c = 1000\,\eta_{conv}/A$ converts m³ to mm, $\hat P_k$ is the forecast rainfall with weight $\lambda = 0.5$, and $\hat V_{max,k}$ is the forecast pumpable volume derated by $\beta = 0.9$. The margin is $m = 10$ mm, and the refill target is $S_{target} = 50$ mm (irrigation never raises ponding above 5 cm). $SP_k$ is evaluated at the planned level. $V_{cap}$ is an optional seasonal withdrawal cap. The weights are $w_v = 1$ per gross mm, $w_u = 20$ (40 in sensitive stages) and $w_o = 0.5$. Shortfall is therefore always more expensive than water, while water is not wasted when the forecasts indicate it is not needed. The soft threshold constraint guarantees that the LP is always feasible. If a shortfall is planned within three days, the engine records a `PLANNED_DEFICIT` flag with its cause (energy- or capacity-limited, or other). Constraint stress is thus reported, never hidden. Only $v_0$ is applied; the actual delivery is $\min(v_0, V_{max,t})$, and the problem is solved again the next day.

### Climatological terminal buffer

A seven-day horizon cannot see an energy deficit that builds up over weeks. In April in Boro, for example, demand is close to pump capacity for an extended period. On development years (2010–2014, which precede the test period), the plain LP therefore kept storage close to the threshold and incurred deficits later. The proposed remedy borrows the sequent-peak principle from reservoir design: the storage needed at the end of the horizon is the largest cumulative shortfall of supply against demand over the following $L = 30$ days, evaluated with training-year climatology:

$$B = \max_{1 \le n \le L} \sum_{j=1}^{n} \left( K_{c,j}\,\overline{ET}_{0,j} + SP_j + \Delta S_{min,j} - \beta\,c\,\bar V_{max,j} - \lambda\,\bar P_j \right)$$ {#eq:buffer}

$\Delta S_{min,j}$ accounts for step-ups of the stage minimum, such as the start of the ponded flowering window. The terminal constraint becomes $S_{H-1} + u_{H-1} \ge \min(S_{min,H-1} + m + B,\; S_{target})$. The buffer is thus positive only when climatology indicates that the solar pump will not keep up. In that case storage is built up in advance; otherwise the water-saving behaviour is unchanged.

### Opportunistic pumping

Because the LP plans with derated forecasts ($\beta < 1$), it may project a deficit even on days when actual sunshine is ample. When the optimal plan contains an energy-limited shortfall anywhere in the horizon, SA-MPC therefore requests pumping up to the refill target. The simulator still caps delivery at the actual $V_{max,t}$. In other words, the farmer is advised to run the pump for as long as the sun allows.

The buffer and the opportunistic rule were introduced, and the design was then frozen, using only the development years (decision log, Appendix A). Their effect on test years is quantified by ablation in Chapter 5.

## Baseline strategies

All strategies share the same field, soil, pump, PV array, land-preparation rule and physics. The delivered volume is always $\min(\text{desired}, V_{max,t})$. When a strategy starts a refill, it continues on following days until storage reaches its target minus 5 mm.

- **CF (continuous flooding).** Refill to 50 mm whenever ponding falls below 20 mm.
- **FI (fixed interval).** Refill to 50 mm every 5 days.
- **AWD (safe AWD).** Refill to 50 mm when storage is at or below $S_{min,t} + 10$ mm, using the same margin as SA-MPC.
- **AWD-R (rainfall-aware AWD).** As AWD, but the event's refill target is reduced by 0.5 × the two-day forecast rainfall, using the same ML forecasts as SA-MPC. The refill is skipped if forecast rain is expected to cover it.
- **ORACLE.** SA-MPC with perfect knowledge of future rainfall, ET₀ and pumpable volume ($\lambda = \beta = 1$). This is an upper bound used to measure the value of perfect information, never a claim of achievable performance.

## Grounded explanation layer

The explanation layer (module `explain.py`) turns each daily decision record into a short explanation in English or Bangla. The record contains the date, season, DAT, pumped volume and depth, storage, stage minimum, forecast rain, forecast capacity, the sensitive-stage indicator and any flags. The layer follows four rules:

1. The engine decides and the layer only explains. It cannot change a quantity or command a pump.
2. Numbers come only from the decision record.
3. Agronomic statements come only from a curated knowledge base whose seven entries each cite a verified reference. They are retrieved by TF-IDF similarity [@pedregosa2011sklearn], in the spirit of retrieval-augmented generation [@lewis2020rag].
4. Every output passes through a numeric-consistency checker. The checker extracts all numbers, including those written in Bangla digits, ignores citation keys, and flags any number not supported by the record.

A prompt builder for an optional LLM back-end applies the same constraints, and any LLM output would have to pass the same checker. In this thesis only the deterministic template generator was evaluated; no generative LLM output was assessed.

## Experimental design

### Experiments

1. **E00 — data characterisation:** climatology, POWER–ERA5 agreement and irradiance trend.
2. **E01 — forecasting:** rolling-origin evaluation, 2015–2025.
3. **E02 — scheduling.** Each experiment was run for Aus, Aman and Boro in each test year 2015–2025 (11 seasons each), using out-of-sample RF forecasts:
   - (a) irrigation requirement with unconstrained supply (an array five times the design size);
   - (b) the main comparison of all strategies at the design array size;
   - (c) a PV-size sweep from 0.5 to 2.0 times the design size;
   - (d) sensitivity with the array re-sized by @eq:size;
   - (e) sensitivity with the array fixed at the base design (E02b);
   - (f) forecast-source and $\lambda$ variants, and ablation of the buffer and opportunistic rules;
   - (g) a seasonal withdrawal cap set at 80 % of median AWD pumping in Boro. This cap is an illustrative scenario, not an official limit.
4. **E04 — explanation audit:** every SA-MPC field day in the test traces was explained in both languages. Each explanation was then perturbed by replacing one engine number with a different value to test detection.

### Statistical analysis

Strategies are compared in pairs across the 11 test years of each season. For H3, a one-sided Wilcoxon signed-rank test [@wilcoxon1945] checks whether SA-MPC pumps less than AWD. Non-inferiority of violation days is tested with a one-sided Wilcoxon test of $\Delta\text{viol} - 1 < 0$, using a margin of one day; zero differences are split between ranks. Medians and interquartile ranges are reported. With 11 pairs, power to detect small effects is limited, and non-significant results are interpreted as inconclusive rather than as evidence of no effect.

### Verification

There are 31 automated tests (pytest), and all of them pass. They cover:

- the FAO-56 worked example;
- Kc curve shape;
- water-balance closure across 15 combinations of state and rainfall;
- zero irradiance giving zero flow, the hydraulic-energy identity, head monotonicity and the minimum-load threshold;
- zero energy-constraint violations and exact mass balance for every strategy;
- explicit deficit reporting when no energy is available;
- no irrigation in a persistently wet season;
- the stage-threshold calendar;
- explanation-checker behaviour, including Bangla digits.

### Reproducibility

Every experiment script writes a manifest recording the code revision, seed, data file and runtime. All forecasting models use a fixed seed (20261124). Hypotheses, metrics and the test period were registered in `research/protocol.md` and committed to version control before any test outcome was inspected. Design changes made on development years are recorded in a decision log. Appendix B lists the commands that reproduce every table and figure.
