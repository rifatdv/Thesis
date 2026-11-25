# System Design and Implementation

This chapter describes how the Solar Intelligence framework is constructed. It presents the overall architecture and workflow, the mathematical models of each component, the proposed scheduling algorithm, the simulation framework, the software implementation and the integration of the language-model advisory layer. The term *system* refers here to the scientific research software; the mobile application is outside the scope of this thesis.

## Proposed System Architecture

The framework is organised in five layers (@fig:arch). The **data layer** acquires and harmonises the public datasets described in Chapter 3. The **modelling layer** contains the physical models — reference and crop evapotranspiration, the paddy-field water balance, photovoltaic generation and pump hydraulics — and the machine-learning forecasting models. The **decision layer** contains the irrigation strategies, of which the proposed scenario-based stochastic model predictive controller (SS-MPC) is one, together with the system sizing procedure. The **evaluation layer** runs season-long simulations and computes performance metrics and statistics. Finally, the **advisory layer** exposes the engine to users through an open-weight language model that retrieves verified documents and calls the engine as a tool. Between the data and modelling layers sits a set of frozen input tables whose checksums every experiment verifies. Each layer depends only on the outputs of the layers beneath it, so that, for example, the language model cannot alter a decision and the strategies cannot see information that would not have been available on the day of the decision.

![Architecture of the Solar Intelligence framework. Solid arrows indicate data flow; the dashed arrow indicates engine outputs that the language model can read only through its tools.](../results/figures/fig_architecture.png){#fig:arch}

## System Workflow

A single decision proceeds as follows. At the end of day *t−1*, the forecasting module issues forecasts of rainfall occurrence, rainfall amount and daily irradiance for days *t* to *t+6*, using only predictors that would have been published by then. The scenario module converts these forecasts into an ensemble of possible rainfall and pumping-capacity sequences. On the morning of day *t*, the decision module reads the current state of the field — the depth of ponded water and the water stored in the root zone — and the crop calendar, and solves an optimisation problem that returns the volume of water to pump today, the expected operating hours, the energy required and the probability that the field will fall below its stage-specific minimum water level within three days. The simulator then delivers the smaller of the requested volume and the volume that the pump can actually deliver with that day's sunshine, advances the water balance by one day and records all fluxes. The advisory layer can be queried at any time and reports the decision in English or Bangla. @fig:workflow shows the workflow of the proposed algorithm.

![Daily workflow of the proposed scenario-based stochastic MPC irrigation scheduler.](../results/figures/fig_workflow.png){#fig:workflow}

## Mathematical Formulation

### Reference and crop evapotranspiration

Daily reference evapotranspiration is computed with the FAO-56 Penman–Monteith equation [@fao56]:

$$ET_0 = \frac{0.408\,\Delta\,(R_n - G) + \gamma\,\frac{900}{T + 273}\,u_2\,(e_s - e_a)}{\Delta + \gamma\,(1 + 0.34\,u_2)}$$ {#eq:pm}

where $ET_0$ is in mm d⁻¹, $R_n$ is the net radiation at the crop surface (MJ m⁻² d⁻¹), $G$ is the soil heat flux (zero for daily steps), $T$ is the mean daily air temperature (°C), $u_2$ is the wind speed at 2 m (m s⁻¹), $e_s$ and $e_a$ are the saturation and actual vapour pressures (kPa), $\Delta$ is the slope of the saturation vapour pressure curve (kPa °C⁻¹) and $\gamma$ is the psychrometric constant (kPa °C⁻¹). Net radiation is derived from satellite irradiance using the FAO-56 net shortwave and net longwave expressions, the actual vapour pressure from the dew-point temperature, and $u_2$ from the 10 m wind speed with the logarithmic profile $u_2 = u_{10}\,4.87/\ln(67.8 \times 10 - 5.42)$. The implementation reproduces FAO-56 Example 18 (3.9 mm d⁻¹), which is included as an automated test.

The crop evapotranspiration under standard conditions and the actual evapotranspiration are

$$ET_c = K_c\,ET_0, \qquad ET_a = K_s\,K_c\,ET_0$$ {#eq:etc}

where $K_c$ follows the FAO-56 piecewise-linear curve for rice (1.05, 1.20 and 0.75 for the initial, mid-season and late stages; the late value lies within the FAO-56 range of 0.90–0.60), with the initial, development, mid-season and late stages occupying 20 %, 25 %, 35 % and 20 % of the field duration of each season as implemented in the code and $K_s$ is the water-stress coefficient defined below [@fao56].

### Paddy-field water balance

The field is described by two state variables: the depth of ponded water $h$ (mm) and the water stored in a root zone of depth $Z_r$, $W$ (mm). The storage limits of the root zone follow from the volumetric water contents at saturation, field capacity and wilting point: $W_{sat} = \theta_{sat} Z_r$, $W_{fc} = \theta_{fc} Z_r$ and $W_{wp} = \theta_{wp} Z_r$. Each day, rainfall $P$ and net irrigation $I$ are added to the pond, water infiltrates until the root zone is saturated, water above the bund height $B$ overflows as runoff $R$, evapotranspiration is drawn first from the pond and then from the soil, and percolation $D$ is removed. The resulting balance is

$$h_{t+1} + W_{t+1} = h_t + W_t + P_t + I_t - R_t - ET_{a,t} - D_t$$ {#eq:wb}

in which every flux is limited by the water available at that point in the daily sequence, so that no water is counted twice and storage never becomes negative. Percolation depends on whether the field is ponded:

$$D_t = \begin{cases} \min(S_p,\,h_t) & h_t > 0 \\ S_p\,\dfrac{W_t - W_{fc}}{W_{sat} - W_{fc}} & h_t = 0,\ W_t > W_{fc} \end{cases}$$ {#eq:perc}

where $S_p$ is the seepage and percolation rate of the puddled field (mm d⁻¹). The second line represents gravity drainage of the saturated soil as a linear reservoir that stops at field capacity. The stress coefficient follows FAO-56:

$$K_s = \begin{cases} 1 & h_t > 0 \ \text{or}\ D_r \le p\,TAW \\ \dfrac{TAW - D_r}{(1 - p)\,TAW} & \text{otherwise} \end{cases}$$ {#eq:ks}

with root-zone depletion $D_r = \max(0, W_{fc} - W)$, total available water $TAW = W_{fc} - W_{wp}$ and depletion fraction $p = 0.20$ for rice [@fao56]. The level that a farmer would observe in an AWD field tube is $L = h$ when the field is ponded and $L = -(W_{sat} - W)/(\theta_{sat} - \theta_{fc})$ otherwise, that is, the depth of the perched water table below the surface. The **unmet crop-water demand** is the transpiration deficit $\sum_t (ET_{c,t} - ET_{a,t})$, and a **stress day** is a day with $K_s < 1$.

### Growth-stage constraints

The lowest acceptable water level $L_{min}(j)$ depends on the number of days after transplanting $j$. The field is kept ponded ($L_{min} = 0$) during the first 14 days after transplanting and from the start of heading until one week after flowering, as given by the BAMIS calendars; safe AWD ($L_{min} = -150$ mm) applies otherwise; and irrigation stops before harvest. A **threshold-violation day** is a field day on which the water level ends below $L_{min}$.

### Photovoltaic generation

Hourly global horizontal irradiance is separated into direct and diffuse components with the Erbs model [@erbs1982] and transposed onto a south-facing array tilted at 24° with the Perez model [@perez1990]. The cell temperature follows the Faiman model [@faiman2008]:

$$T_c = T_a + \frac{G_{poa}}{U_0 + U_1\,v}$$ {#eq:faiman}

where $T_a$ is the air temperature, $G_{poa}$ the plane-of-array irradiance (W m⁻²), $v$ the wind speed and $U_0$, $U_1$ heat-loss coefficients (pvlib defaults). The DC output of each module at its maximum power point is computed with the CEC single-diode model for the Jinko JKM400M-72L module (400.3 W at standard test conditions) and reduced by 7 % for soiling, mismatch and wiring losses [@anderson2023; @cec_db]. The array power is the module power multiplied by the number of modules $N$.

### Pump hydraulics

The pump is a centrifugal unit driven through a variable-frequency drive. At speed ratio $n$ its head–flow curve and the system curve are

$$H_p(Q, n) = H_0\,n^2 - a\,Q^2, \qquad H_s(Q) = H_{st} + k\,Q^2$$ {#eq:curves}

where $Q$ is the flow (m³ h⁻¹), $H_0$ the shut-off head at rated speed, $H_{st}$ the static lift (groundwater depth plus drawdown, m) and $k$ the friction coefficient. The operating point is the intersection of the two curves, $Q(n) = \sqrt{(H_0 n^2 - H_{st})/(a + k)}$, which is positive only when $H_0 n^2 > H_{st}$. The electrical power drawn is

$$P_{in} = \frac{\rho\,g\,(Q/3600)\,H}{\eta_p(Q/n)\,\eta_m\,\eta_{vfd}}$$ {#eq:pin}

where $P_{in}$ is in W, $Q$ in m³ h⁻¹ (divided by 3,600 to give m³ s⁻¹), $H$ in m, with water density $\rho$, gravitational acceleration $g$, pump efficiency $\eta_p$ (a parabola about the best-efficiency point, maximum 0.70), motor efficiency $\eta_m = 0.88$ and drive efficiency $\eta_{vfd} = 0.96$. For each hour the available DC power is converted to flow by inverting this relationship numerically, up to the flow at rated speed. Because Eq. @eq:pin tends to zero as the flow tends to zero, the model contains no no-flow shaft power, and an explicit start-up threshold is therefore required: the pump runs only when the available power exceeds $P_{start}$, defined as the power at the first speed step, $(1 - n_{min})/399$, above the minimum flowing speed $n_{min} = \sqrt{H_{st}/H_0}$. During the work it was found that an earlier implementation took this threshold from the first point of a 400-point lookup table, so that the simulated pumping hours depended on the table resolution (22,749 hours with 400 points and 41,839 hours with 40,000 points for the Niamatpur system over 2015–2025). The explicit definition reproduces the earlier 400-point values exactly, so the sizing results remained valid, while making the result independent of the table. Because the threshold has no physical source in this model, it is treated as an assumption and varied by ±50 % in the sensitivity analysis. Summing over the hours of a day gives the PV-limited pumping capacity $C_t$ (m³ d⁻¹). A pumped volume $V$ applied to an area $A$ with conveyance and application efficiency $\eta_{app}$ gives a net irrigation depth $I = 1000\,\eta_{app} V / A$ (mm).

### System sizing

Each site is sized for one hectare of rice, using the training years 2015–2021 only. The **design daily volume** $V_d$ is the conventional crop-based value: the peak 15-day mean of the daily crop requirement $K_c ET_0 + S_p$, divided by the application efficiency and converted to cubic metres, with no credit for rainfall. Land preparation is not included in $V_d$; instead, the number of days the sized system needs to deliver the land-preparation volume is computed and reported separately. The **conventional analytical method** sizes the array as

$$P_{pv} = \frac{\rho\,g\,H\,V_d}{3.6\times10^{6}\;\eta_{sub}\;PSH\;PR}$$ {#eq:size}

where $H$ is the total dynamic head, $\eta_{sub}$ the pump–motor–drive efficiency, $PSH$ the mean daily plane-of-array irradiation in the design period (kWh m⁻² d⁻¹, "peak sun hours") and $PR = 0.75$ an assumed performance ratio. The **simulation-based method** proposed here selects the smallest number of modules $N$ (up to 400) for which the hourly PV–pump simulation, with the pump matched to the array, delivers in at least 90 % of the seven-day windows of the design seasons as much water as the crop requires in the same seven days. The seven-day window reflects the storage of a bunded paddy field, which can bridge a few cloudy days, and comparing it with the time-varying requirement of the same window avoids oversizing for the late season, when the requirement is lower. Because the pump is scaled with the array, daily capacity grows in proportion to $N$, so the smallest feasible $N$ can be found by bisection. The governing season is the one that needs the most modules, and the site's system has that number of panels.

These sizing rules were revised twice after the training-year sizing results had been inspected, and before any validation or test simulation was run (decision log D-2A-005 to D-2A-008). The first version required the design volume on 90 % of individual days and included land preparation in $V_d$. No array of up to 400 modules could meet the first condition, because overcast monsoon days give almost no PV output whatever the array size, and including land preparation in $V_d$ produced about 18 kWp per hectare, roughly ten times what is typical in Bangladesh, because it assumes that a 0.5 m root zone is saturated and ponded within a week with no staggering between fields. These revisions are a methodological choice of this study and are reported as such. Because the sized systems take longer than a week to prepare a field, the land-preparation window used in the scheduling simulations is, for each site and season, the larger of seven days and the median number of days the site's system needed in the training years; all strategies use the same window, so the comparison between them is not affected.

## Algorithm Implementation

### Forecasting models

For each lead time $k = 1, \ldots, 7$, separate models predict the probability of rain (≥ 1 mm), the rainfall amount and the daily irradiance on day $t+k$ from predictors available at the end of day $t$. The candidate model families are regularised logistic or ridge regression, random forests [@breiman2001] and XGBoost [@chen2016]. Their hyper-parameters are selected on the validation years, after which the selected configuration is refitted on the training and validation years and evaluated once on the test years (Chapter 3).

### Scenario generation

To represent forecast uncertainty, an analog ensemble is used. For each lead time, a pool of past forecasts and the corresponding observations is created from out-of-fold predictions on the training years. Given today's forecast for lead $k$, the 40 pool entries whose standardised forecast vector (rain probability, rainfall amount and irradiance) is closest, within ±45 days of the same calendar date, are identified, and $S = 20$ scenarios are drawn from their observed outcomes. The observed irradiance of each analog is converted to pumping capacity with a monotone (isotonic) regression fitted on the training years. In this way the scenarios inherit the error structure of the forecasting model without assuming a distribution.

### Scenario-based stochastic MPC

The scheduler applies the established framework of two-stage stochastic model predictive control [@mayne2014] to the paddy field and the solar pump; its contribution lies in this application-specific formulation, not in the optimisation method. Each morning it solves the linear programme

$$\min_{v_0,\,v,\,u,\,o}\; w_v\,g(v_0) + \frac{1}{S}\sum_{s=1}^{S}\sum_{k=0}^{H-1}\Big[w_v\,g(v_k^s)\,\mathbb{1}_{k\ge1} + w_{u,k}\,u_k^s + w_o\,o_k^s\Big]$$ {#eq:obj}

subject to, for every scenario $s$ and horizon day $k$,

$$X_k^s = X_{k-1}^s + c\,v_k^s + R_k^s - K_{c,k}\,\overline{ET}_{0,k} - D_k - o_k^s$$ {#eq:lpwb}

$$X_{k-1}^s + c\,v_k^s \le X_{tgt}, \quad X_k^s \le X_{sat} + B, \quad X_k^s + u_k^s \ge X_{min,k} + m$$ {#eq:lpcons}

$$0 \le v_k^s \le C_k^s, \quad v_0^s = v_0, \quad v_0 + \sum_{k\ge1} v_k^s \le V_{left}$$ {#eq:lpcap}

Here $X = h + W$ is the total field water storage (mm), $v_k^s$ the pumped volume (m³), $g(v) = 1000 v/A$ the gross depth (mm), $c = 1000\,\eta_{app}/A$, $R_k^s$ and $C_k^s$ the scenario rainfall and pumping capacity, $\overline{ET}_0$ the climatological reference evapotranspiration, $D_k$ the drainage linearised at the planned level, $X_{min,k}$ the storage corresponding to the stage-specific minimum level, $m$ a safety margin, $X_{tgt}$ the storage at 50 mm of ponding (irrigation never fills above it), $u$ and $o$ slack variables for shortfall below the minimum and for overflow, and $V_{left}$ the remaining seasonal groundwater budget. The weights $w_v = 1$, $w_u$ (doubled in sensitive stages) and $w_o$ express that a shortfall is more costly than water and that overflow wastes water. The constraint $v_0^s = v_0$ enforces non-anticipativity: today's decision must be the same in all scenarios, whereas future decisions may adapt to each scenario; in the implementation this is achieved with a single first-stage variable shared by all scenarios. Today's upper bound on $v_0$ is the mean of the scenario capacities for today, which are derived from forecasts, not from the day's realised sunshine. The remaining groundwater budget $V_{left}$ limits the planned pumping of every scenario in the linear programme, and the simulator additionally never delivers more than the remaining budget. The stress probability reported to the user is the fraction of scenarios in which the plan contains a shortfall of more than 1 mm within three days. If that probability exceeds a threshold and the plan already uses all of today's expected capacity, the scheduler requests the volume needed to reach the refill target, to be pumped at whatever power the day provides, because waiting would only increase the risk. In the code this request is written as $\min(C_t, v_{refill})$ using the day's realised capacity $C_t$. Because the simulator delivers $\min(\text{request}, C_t, V_{left})$, the delivered volume is exactly the same as for a request of $v_{refill}$, so the realised capacity does not give the controller any information about the future; it only changes the logged request. Algorithm 4.1 summarises the procedure.

| Algorithm 4.1: SS-MPC daily decision |
|---|
| **Input:** state $(h_t, W_t)$; day after transplanting $j$; forecasts for leads 1–7 issued on day $t-1$; analog pool; capacity map; remaining budget $V_{left}$ |
| 1. If $L_{min}(j)$ is undefined (final drainage), return $v_0 = 0$. |
| 2. For $k = 0, \ldots, 6$: draw $S$ analogs for lead $k+1$; set $R_k^s$ to their rainfall and $C_k^s$ to the capacity of their irradiance. |
| 3. Compute $K_{c,k}$, $\overline{ET}_{0,k}$, $X_{min,k}$, $D_k$ from the crop calendar, climatology and soil. |
| 4. Build and solve the linear programme of Eqs. @eq:obj–@eq:lpcap with HiGHS. |
| 5. Compute the stress probability $\pi = \frac{1}{S}\sum_s \mathbb{1}[\max_{k<3} u_k^s > 1]$. |
| 6. If $\pi \ge \pi^*$ and $v_0$ equals today's expected capacity, request $v_{refill}$ and pump at the available power until the refill target is reached (delivered volume $= \min(v_{refill}, C_t, V_{left})$). |
| 7. **Return** $v_0$, operating hours, energy, $\pi$ and reasons. |
: Pseudocode of the proposed scheduler. {#tbl:alg}

### Baseline strategies

Three reference strategies are implemented with the same simulator. The **fixed schedule** refills the field to 50 mm every four days. **Conventional AWD** refills to 50 mm when the field-tube level falls to 10 mm above the stage minimum in AWD periods (that is, to −140 mm) and, in periods in which the field must stay ponded, when the ponding depth falls to 20 mm. **Rainfall-aware irrigation** follows AWD but lowers the refill target by 70 % of the forecast rainfall of the next two days and skips the refill when the forecast rain alone is expected to keep the field above its minimum. All strategies use the same land-preparation rule, which saturates the soil and establishes 50 mm of ponding before transplanting, within the same site- and season-specific preparation window.

## Simulation Framework

The simulator advances one day at a time from the start of land preparation to harvest. On each day it obtains the requested volume from the active strategy, limits it by the PV-limited capacity of that day and by the remaining groundwater budget, computes the pump operating hours and energy by running the pump in the hours with the highest flow until the volume is delivered, and advances the water balance. All strategies start from the same initial soil moisture, which is derived from the ERA5-Land soil-moisture estimate at the start of land preparation and mapped to the site's soil water-retention range. A season is simulated for each combination of site, season, year and strategy, and the resulting daily traces and seasonal metrics are stored for analysis. Mass conservation is checked every day, and the delivered volume is checked against the capacity; every simulation reports its largest water-balance residual and any capacity violation, and the daily water balance is also covered by a property-based automated test.

## Software Implementation

The framework is implemented in Python 3.12 as a package (`solarintel`) with the modules listed in @tbl:modules. Numerical work uses NumPy, pandas and SciPy; machine learning uses scikit-learn and XGBoost [@chen2016]; photovoltaic modelling uses pvlib [@holmgren2018; @anderson2023]; the linear programmes are solved with the HiGHS solver through SciPy; and the language model is run with the Hugging Face Transformers library, on a Colab T4 GPU in FP16 for the evaluation reported here. All raw downloads are logged with checksums, the processed inputs are frozen with a SHA-256 manifest, every experiment writes its outputs, configuration and provenance to the `results` directory, the random seed is fixed, and the code is under version control with 44 automated tests. Twelve executable Jupyter notebooks (dataset validation, preprocessing, exploratory analysis, rainfall and irradiance prediction, water requirement, sizing, pump simulation, scheduling, statistics, language-model evaluation and final results) run the same scripts on a local computer or on Google Colab and keep their outputs; files are exchanged with Colab through Google Drive and verified with SHA-256 checksums in both directions.

| Module | Responsibility |
|---|---|
| `acquire.py` | Download and logging of all datasets and documents |
| `data.py` | Harmonisation, reference rainfall, ET₀, soil parameters (Saxton–Rawls) |
| `et0.py`, `paddy.py` | FAO-56 equations; two-storage paddy water balance |
| `pv.py`, `pump.py`, `sizing.py` | Hourly PV model; VFD centrifugal pump; system sizing |
| `forecast.py`, `scenarios.py` | Forecasting models with latency; analog-ensemble scenarios |
| `sim.py`, `mpc.py`, `harness.py` | Season simulator and baselines; SS-MPC; experiment assembly |
| `advisor.py` | Retrieval, tool calling, LLM interface and numeric-unit validator |
| `nb.py` | Shared notebook set-up for Colab and local execution; checksum checks |
: Modules of the `solarintel` research package. {#tbl:modules}

## System Integration

The advisory layer integrates the language model with the engine through three structured tools: `get_irrigation_advice(site, season, date)`, which returns the engine's decision record; `get_system_sizing(site, season)`, which returns the sized system; and `search_documents(query)`, which retrieves passages from a corpus built only from documents whose content was verified during the literature review. The model, Qwen2.5-1.5B-Instruct [@qwen2025], has open weights and is small enough to run on a single consumer GPU or, more slowly, on a CPU, so that the advisory could in principle work without a commercial service. It receives a system instruction to obtain every number from the tools, to cite retrieved passages by identifier and to decline when the information is not available. Its answer is then examined by a deterministic validator that extracts every number together with its unit — in English or Bangla digits and units — and accepts it only if a tool returned the same value in the same unit within rounding tolerance; cited document identifiers must also have been retrieved. An answer that fails is regenerated once with feedback describing the problem. The regenerated answer is then delivered whether or not it passes, and the validator's verdict is stored with it; the implementation does not replace a failing answer with a template, so such failures remain visible in the evaluation of Chapter 5. In this design, retrieval provides context and provenance [@lewis2020], tool calls provide the numbers [@schick2023], and the validator guards against the residual risk of hallucination [@ji2023].
