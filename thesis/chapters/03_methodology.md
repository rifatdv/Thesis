# Research Methodology

This chapter explains how the research was carried out. It describes the overall research framework, the study area, the datasets and how they were collected, preprocessed and explored, the features and models used for forecasting, the procedure for training and validating them, the evaluation metrics and the setup of the computational experiments. The design of the irrigation scheduler and the physical models are presented in Chapter 4.

## Research Framework

The research followed a data-driven experimental design in eight steps (@fig:method). A structured literature review was carried out first, and its findings were used to formulate research questions and hypotheses, which were written into a research protocol and committed to version control before any model was trained (Appendix A). Public datasets for 2015–2025 were then acquired with logged and reproducible scripts, harmonised and explored. Forecasting models were trained on 2015–2021 and tuned on 2022–2023. The physical models were implemented and verified against reference examples, and the photovoltaic pumping systems were sized using the training years only. The proposed scheduler was designed and its parameters were selected on the validation years. Finally, all configurations were frozen and evaluated once on 2024–2025, and the language-model advisory layer was evaluated on a documented bilingual test set.

![Research methodology. Each stage uses only the data periods shown; the test years are used once, after all choices have been frozen.](../results/figures/fig_methodology.png){#fig:method}

A deliberate principle of the framework is that every decision is evaluated under conditions that would have been available in practice. Forecasts are made only from predictors that would have been published by the time of the decision, all irrigation strategies face the same physical constraints, and simulated results are clearly distinguished from field observations, which this study does not have.

## Study Area

Naogaon District lies in north-western Bangladesh between about 24.5° and 25.2° N and 88.4° and 89.2° E and consists of eleven upazilas (sub-districts) (@fig:area). Its western part belongs to the Barind Tract, an elevated Pleistocene terrace, whereas the south-east drains towards the Atrai river and the Chalan Beel floodplain. The Copernicus digital elevation model gives an elevation of 38 m at the centroid of Porsha upazila, 23–29 m in Niamatpur, Patnitala and Sapahar, and 13–14 m in Naogaon Sadar, Atrai and Raninagar. Rice is the principal crop in all three seasons, and Naogaon is included, together with Rajshahi, Chapainawabganj and Natore, in the Rajshahi region of the national crop-weather calendars [@bamis_calendar].

![Study area. (a) Location of Naogaon District in Bangladesh; (b) upazilas, the four simulation sites, mean annual CHIRPS v3 rainfall 2015–2025 and the boundaries of the MERRA-2 grid cells used by NASA POWER meteorology. Boundaries: geoBoundaries (BBS/OCHA) [@geoboundaries].](../results/figures/fig_study_area.png){#fig:area}

Four simulation sites were selected before any outcome was computed, using the upazila centroids from the official administrative boundaries [@geoboundaries]. Porsha and Niamatpur represent the High Barind Tract, Naogaon Sadar represents the central part of the district and Atrai represents the low-lying floodplain. Together they span the district's elevation gradient (13–38 m), its range of rainfall and its range of soil textures. Choosing centroids rather than individual farms keeps the selection reproducible, but it also means that the sites represent typical rather than specific fields.

## Dataset Description (2015–2025)

@tbl:datasets summarises the datasets, their role and their native resolution; full metadata are provided in the dataset registry (Appendix B). The datasets fall into three groups. Time-series datasets — NASA POWER, CHIRPS v3, ERA5, ERA5-Land and the archived numerical forecasts — cover 1 January 2015 to 31 December 2025, except the forecast archive, which begins in February 2024. Static datasets — SoilGrids, the elevation model and the administrative boundaries — describe the sites and were not forced into a time-series format. Reference documents — the FAO-56 guidelines, the BAMIS crop calendars, and the SREDA and IDCOL solar-irrigation statistics — provide parameters and context rather than measurements.

| Dataset | Variables used | Native resolution | Role | Class |
|---|---|---|---|---|
| NASA POWER daily and hourly [@power_docs; @gelaro2017] | irradiance, temperature, humidity, wind, pressure, cloud, rainfall | ~1° (solar), 0.5°×0.625° (meteorology); hourly/daily | PV simulation; irradiance target; operational predictors | Mandatory |
| CHIRPS v3 monthly [@funk2015; @chirps_v3] | rainfall | 0.05°; monthly | Station-blended rainfall totals | Mandatory |
| ERA5 [@hersbach2020; @openmeteo_api] | rainfall timing, 10 m wind | 0.25°; daily | Reference rainfall timing; idealised predictors | Mandatory |
| ERA5-Land [@munozsabater2021; @openmeteo_api] | temperature, dew point, humidity, soil moisture | 0.1°; daily/hourly | ET₀ inputs; initial soil moisture; idealised predictors | Mandatory |
| Archived NWP (ECMWF IFS, GFS) [@openmeteo_api] | forecast rainfall and irradiance, leads 1–7 d | ~0.25°; hourly | Operational forecast benchmark (test period) | Mandatory |
| SoilGrids 2.0 [@poggio2021] | clay, sand, silt, bulk density, organic carbon | 250 m; static | Soil hydraulic parameters (via [@saxton2006]) | Mandatory |
| BAMIS crop calendars [@bamis_calendar] | stage weeks, durations, phase water requirement | Rajshahi region | Crop calendars of Aus, Aman, Boro | Mandatory |
| FAO-56 [@fao56] | ET₀ method, Kc, stage lengths, rooting depth, p | – | Crop-water model | Mandatory |
| SREDA, IDCOL [@sreda_sip; @idcol_sip] | number and capacity of solar pumps | national | Context for sizing | Supplementary |
| NASA SMAP [@entekhabi2010] | surface soil moisture | 9–36 km | Not used: download requires registration | Unavailable |
| BWDB, BMDA groundwater; BBS statistics | groundwater levels; crop statistics | – | Not machine-accessible at retrieval (login / DNS failure) | Unavailable |
: Datasets used in this study. {#tbl:datasets}

## Data Collection

All datasets were downloaded by a single Python module that records, for every file, the request URL, the UTC retrieval time, the size and a SHA-256 checksum, and that never overwrites an existing file. NASA POWER was queried through its point API for each site, with daily data in the agroclimatology community and hourly data in UTC in the renewable-energy community. ERA5, ERA5-Land and the archived forecasts were obtained from the Open-Meteo historical and previous-runs interfaces [@openmeteo_api]; the latter returns, for each hour, the value forecast by the model run issued *k* days earlier, which allows forecasts to be evaluated as they were actually issued. CHIRPS v3 monthly totals were read directly from the provider's cloud-optimised GeoTIFF files, extracting only a window around Naogaon. SoilGrids properties were sampled from ISRIC's public raster files at each site. The BAMIS calendars were downloaded as PDF documents and transcribed from their stage diagrams, and the FAO-56 chapters and the solar-irrigation statistics were saved as HTML.

Several obstacles shaped the dataset design, and they are reported rather than hidden. Open-Meteo's ERA5-Land archive returned no values for precipitation, radiation and wind, so these variables were taken from ERA5. SoilGrids does not provide water-retention layers in its current release, so the hydraulic parameters were estimated with pedotransfer functions. SMAP soil moisture requires registration with NASA Earthdata, the national groundwater portal requires a login, the BMDA irrigation portal could not be resolved, and the Bangladesh Rice Knowledge Bank pages contained injected spam rather than variety information at the time of retrieval. Free-tier rate limits of the Open-Meteo service also delayed part of the download. No missing record was filled with invented values.

## Data Preprocessing

The raw data were converted into one harmonised daily table per site. Daily values from all sources were aligned on the local calendar day (UTC+6). Wind speed at 10 m was converted to 2 m with the FAO-56 logarithmic profile. SoilGrids values were converted from their mapped units to conventional units and averaged over the top 30 cm, weighted by layer thickness, and the water contents at saturation, field capacity and wilting point were estimated with the Saxton–Rawls equations from sand, clay and organic matter [@saxton2006]. Organic matter was taken as 1.724 times organic carbon.

Three derived variables require explanation. First, the **reference daily rainfall** combines the strengths of two products. CHIRPS blends satellite estimates with station observations and is most reliable at monthly and pentadal scales; its own documentation notes that its daily values are not independent but are disaggregated from pentads [@funk2015; @chirps_v3]. ERA5 provides physically consistent daily timing. The reference rainfall therefore uses the daily pattern of ERA5, rescaled within each month so that the monthly total equals the CHIRPS value at the site's 0.05° pixel; in months in which ERA5 has almost no rain but CHIRPS has some, the CHIRPS total is spread evenly over the days, following the same rule as the CHIRPS daily product. Second, **reference evapotranspiration** is computed with the FAO-56 Penman–Monteith equation from ERA5-Land temperature and dew point, ERA5 wind and NASA POWER satellite irradiance. Third, the **initial soil moisture** of each season is derived from the ERA5-Land soil-moisture estimate at the start of land preparation, expressed as a relative wetness between its 2nd and 98th percentiles in the training years and mapped onto the site's wilting-point-to-saturation range. These model estimates are not field measurements and are used only to initialise the simulation consistently.

Quality control checked for missing values, fill values (−999), duplicated time stamps, physically implausible values and the hour-labelling convention of the hourly irradiance, whose mean diurnal cycle was confirmed to be centred on local solar noon.

## Exploratory Data Analysis

<!-- EDA section written after e01_data.py outputs are available -->

## Feature Engineering

Forecasts are issued at the end of day $t$ for days $t+1$ to $t+7$. The predictors describe the recent state of the atmosphere and the land surface: rainfall on the latest available day and the previous day; rainfall totals over 3, 7, 15 and 30 days and the number of wet days in the last week; maximum, minimum and dew-point temperature, relative humidity, the diurnal temperature range, the dew-point depression and the three-day change in humidity; wind speed; soil moisture in the top two layers; irradiance on the latest day and its three- and seven-day means, the clearness index and cloud amount; surface pressure and its one- and three-day changes; specific humidity and its three-day change; the seasonal cycle (sine and cosine of the day of year); the climatological values of the three targets for the target date, computed from the training years only; and indicator variables for the four sites.

The availability of these predictors depends on the publication delay of their source, and two settings are therefore distinguished. In the **idealised** setting all predictors are assumed to be available on the day they describe; this reproduces the common practice in the literature and gives an upper bound on attainable skill. In the **operational** setting, predictors are taken only from sources that are published quickly enough to support a daily decision. ERA5-Land is released with a delay of two to three months [@munozsabater2021] and is therefore excluded, and the NASA POWER predictors, which its documentation describes as available within several days of real time [@power_docs], are lagged by three days. In this setting the rainfall predictors come from NASA POWER rather than ERA5. CHIRPS is never used as a predictor, only as part of the target.

## Model Selection

Three targets are forecast: rain occurrence (at least 1 mm), daily rainfall amount and daily global irradiance. For occurrence, the candidate models are L2-regularised logistic regression, a random forest classifier [@breiman2001] and an XGBoost classifier [@chen2016]; for amount and irradiance they are ridge regression, a random forest regressor and an XGBoost regressor. These families were chosen because they span linear, bagged and boosted models, handle heterogeneous predictors without extensive preprocessing and are widely used for agricultural and weather prediction [@liakos2018; @wrm2024]. Deep sequence models were not used: with eleven years of daily data at four partly overlapping grid cells, the risk of over-fitting would be high and there is no evidence that they would outperform tree ensembles on tabular predictors of this size. Climatology (the mean for the calendar day over the training years, smoothed with a ±15-day window) and persistence (the latest available value) are the reference forecasts. Archived ECMWF IFS and GFS forecasts serve as an independent, physically based benchmark on the test period.

## Model Training and Validation

The data were split chronologically into a training period (2015–2021), a validation period (2022–2023) and a test period (2024–2025). Training rows are those whose *target* date lies in the training period, so that no target from a later period influences a model. For every lead time, target and model family, a small grid of hyper-parameters (@tbl:grid) was fitted on the training period and scored on the validation period with the Brier score or the mean squared error. For each target, the model family with the lowest mean validation score across lead times was selected, together with its best hyper-parameters at each lead time. The selected configuration was then refitted on 2015–2023 and evaluated once on the test period. Standardisation was fitted within each model pipeline on the training rows only, and a fixed random seed was used throughout.

| Model family | Hyper-parameter grid |
|---|---|
| Logistic regression (L2) | C ∈ {0.05, 0.5, 5} |
| Ridge regression | α ∈ {0.1, 10, 100} |
| Random forest (300 trees) | min. samples per leaf ∈ {5, 20, 50}; max. features ∈ {√p, 0.5p} |
| XGBoost (400 rounds, subsample 0.8) | max. depth ∈ {2, 4, 6}; learning rate ∈ {0.03, 0.1} |
: Hyper-parameter grids searched on the validation period. {#tbl:grid}

Two further forecast sets were produced for the scheduling experiments. Forecasts for the validation seasons came from models trained on 2015–2021 only, and forecasts for the test seasons from models refitted on 2015–2023. An out-of-fold pool, used to generate scenarios, was obtained by training on six of the seven training years and predicting the seventh, in turn. The test years 2024–2025 were also used as test years in an earlier, superseded version of this project; although no model, result or code from that version was reused, the test period cannot be described as completely unseen.

## Evaluation Metrics

Rain occurrence is evaluated with the Brier score, $BS = \frac{1}{N}\sum_i (p_i - o_i)^2$, where $p_i$ is the forecast probability and $o_i$ the observed outcome; with the area under the ROC curve; and with precision, recall and F1-score at a probability threshold of 0.5. Rainfall amount and irradiance are evaluated with the mean absolute error (MAE), the root mean squared error (RMSE) and the coefficient of determination (R²). Skill relative to a reference forecast is

$$SS = 1 - \frac{S_{model}}{S_{ref}}$$ {#eq:skill}

where $S$ is the Brier score or the mean squared error, so that positive values indicate improvement over the reference [@gneiting2007]. Uncertainty in skill is estimated with a block bootstrap that resamples calendar months, preserving the dependence of days within a month [@efron1979; @kunsch1989].

The scheduling strategies are evaluated with the seasonal pumped volume (m³ ha⁻¹), the unmet crop-water demand (the transpiration deficit, mm), the number of stress days ($K_s < 1$) and threshold-violation days, the solar energy utilisation (the share of the available PV energy used by the pump), the pump operating hours, the delivered volume, the energy per cubic metre, the decision reliability (the share of irrigation requests that could be delivered in full on the day) and constraint violations, which must be zero. The required PV capacity and number of panels are evaluated in the sizing experiments.

## Experimental Setup

The experiments were run on a laptop computer with an 11th-generation Intel Core i5 processor (four cores, eight threads) and 7.7 GB of memory, without a graphics processor, using Python 3.12 in a project-local virtual environment. The scheduling experiments simulate each combination of four sites, three seasons, and the relevant years for five strategies: fixed schedule, conventional AWD, rainfall-aware irrigation, the proposed SS-MPC and a perfect-information oracle, which is reported only as an upper bound. The primary evaluation uses the test years 2024–2025 (24 site-seasons). Because two test years are few, a secondary evaluation over all eleven years 2015–2025 is also reported; in it, every season is simulated with forecasts that were not trained on that season's year, and the scenario pool excludes that year. Paired differences between strategies are summarised by their median and mean with 95 % confidence intervals from a cluster bootstrap that resamples season-years, because sites in the same season-year share weather and are not independent. Sensitivity analyses vary the groundwater depth, pump efficiency, PV capacity, seepage and percolation, root-zone depth, irrigation efficiency and forecast quality. Ablation experiments remove individual components of the proposed scheduler.
