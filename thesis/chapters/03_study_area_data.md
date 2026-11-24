# Study Area and Data

## Study area

Naogaon district lies in north-west Bangladesh, in the Rajshahi division. Parts of the district belong to the Barind Tract, where groundwater decline has been documented [@swrm2016barind; @mojid2019water]. This study uses a single representative point at 24.80° N, 88.93° E in the vicinity of Naogaon Sadar. The point coincides with the native NASA POWER grid cell used for the meteorological data, whose reported elevation is 24 m. The results describe this point and are not generalised to the whole district, whose soils, groundwater depths and cropping calendars vary.

The climate is monsoonal (@tbl:clim, @fig:climate). Mean annual rainfall at the grid point over 2001–2025 is about 1,500 mm, and about 90 % of it falls between May and October. The dry season from November to March receives very little rain, while ET₀ rises to more than 6 mm d⁻¹ in April. Daily irradiance peaks in April at about 20 MJ m⁻² d⁻¹ and is lowest in December and January (about 12 MJ m⁻² d⁻¹), which coincides with Boro land preparation.

::table tables/climatology.csv {#tbl:clim} Monthly climatology at the study point, 2001–2025 (NASA POWER; ET₀ computed with FAO-56 Penman–Monteith).

![Monthly rainfall, reference evapotranspiration and irradiance at the study point (2001–2025), with the representative field periods of Boro, Aus and Aman rice used in this study.](../results/figures/fig_climate.png){#fig:climate}

## Rice seasons and crop calendar

The three rice seasons are represented by typical transplanting dates and by the field durations of widely grown BRRI varieties (@tbl:calendar). Total growth durations of about 140 d (BRRI dhan28, Boro), 115 d (BRRI dhan48, Aus) and 135 d (BRRI dhan49, Aman) were taken from BRRI variety descriptions. The seedbed period was subtracted to obtain the field period. Each season is preceded by a ten-day land-preparation (soaking and puddling) period. Transplanting dates vary across farms and years; the fixed dates used here are an assumption, and their consequences are discussed in Chapter 6.

| Season | Reference variety | Transplanting (assumed) | Field duration | Land preparation | Initial soil moisture |
|---|---|---|---|---|---|
| Boro | BRRI dhan28 | 25 January | 105 d | 10 d before transplanting | halfway between field capacity and wilting point |
| Aus | BRRI dhan48 | 20 April | 90 d | 10 d | halfway between field capacity and wilting point |
| Aman | BRRI dhan49 | 25 July | 105 d | 10 d | field capacity |
: Representative crop calendar used in the simulations (assumptions; see text). {#tbl:calendar}

::table tables/season_weather.csv {#tbl:seasonwx} Weather during the field period of each season, 2001–2025 (NASA POWER).

@tbl:seasonwx shows why the seasons must be analysed separately. Boro receives a median of only 140 mm of rain during the field period, against more than 530 mm of ET₀, and its longest dry spell is typically 27 days. Aus and Aman receive several hundred millimetres of rain, but Aman still experiences dry spells of two weeks or more.

## Data sources

@tbl:datareg lists the datasets. All were downloaded by a script (`src/solarintel/data_fetch.py`). Each download was logged with its URL, UTC retrieval time, SHA-256 checksum and size (`data/metadata/download_log.jsonl`). Raw files are never edited.

| Dataset | Variables used | Resolution | Period | Role | Type |
|---|---|---|---|---|---|
| NASA POWER daily (AG community) [@nasapower_docs] | rainfall (PRECTOTCORR), irradiance, clear-sky irradiance, clearness index, Tmax, Tmin, Tmean, dew point, RH, wind 2 m, pressure, humidity, cloud | MERRA-2 0.5°×0.625° meteorology; ~1° CERES/SYN1deg irradiance; daily | 2001–2025 | "Truth" weather, forecasting predictors and targets, ET₀ | Reanalysis + satellite-derived |
| NASA POWER hourly (RE community) | global horizontal irradiance, air temperature, wind 2 m | as above; hourly (UTC) | 2001–2025 | PV and pump simulation | Reanalysis + satellite-derived |
| ERA5 via Open-Meteo archive [@hersbach2020era5; @openmeteo_archive] | daily rainfall, irradiance, ET₀ | ~0.25°; daily | 2001–2025 | Independent cross-check | Reanalysis |
| SoilGrids 2.0 [@poggio2021soilgrids] | clay, sand, silt, bulk density, organic carbon, pH, water content at 33 and 1500 kPa | 250 m; 0–60 cm | – | Soil hydraulic parameters | Model prediction |
| FAO-56 [@allen1998fao56] | Penman–Monteith equations, rice Kc and stage lengths | – | – | Crop water model | Standard |
: Dataset register (full metadata in `data/metadata/`). {#tbl:datareg}

## Data quality and cross-checks

The daily POWER series (9,131 days) and the hourly series (219,144 hours) contain no missing values or fill values for the variables used. Hourly irradiance was requested in UTC. The mean diurnal profile is symmetric about 06:00 UTC, which agrees with the computed solar noon at 88.93° E (about 06:04 UTC) when each value is taken as the average over the following hour. This convention was therefore used for the solar-position calculations.

Because no gauge record was available to this study, POWER rainfall was cross-checked against ERA5 (@tbl:agree, @fig:crosscheck). The two products agree well at monthly scale (r = 0.88) and in wet-day frequency (44 % of days with at least 1 mm in both). However, ERA5's mean annual rainfall is about 18 % higher. Daily agreement is moderate (r = 0.63), as expected for convective rainfall at a point. This discrepancy is a genuine source of uncertainty for absolute irrigation volumes. It affects all strategies equally, so the comparisons between them are less sensitive to it.

::table tables/data_agreement.csv {#tbl:agree} Agreement between NASA POWER and ERA5 at the study point, and irradiance trend, 2001–2025.

A noteworthy feature of the irradiance record is a statistically significant decline. Annual mean irradiance has Kendall's τ = −0.60 (p < 0.001), and modelled PV DC yield falls by about 5.4 kWh kWp⁻¹ yr⁻¹ per year, from a mean of 1,476 kWh kWp⁻¹ in 2001–2014 to 1,400 kWh kWp⁻¹ in 2015–2025. The cause is not investigated here; changes in aerosols, cloud or the satellite processing chain are all possible. The decline matters for this study because any sizing or forecasting method that relies on earlier-year climatology will tend to overestimate the solar resource in later years.

![Annual rainfall from NASA POWER and ERA5 (left) and modelled PV DC yield per kWp with linear trend (right), 2001–2025.](../results/figures/fig_data_crosscheck.png){#fig:crosscheck}

## Soil

The SoilGrids predictions for the study point indicate a clay soil: about 44 % clay, 37 % silt and 19 % sand in the top 30 cm, with a bulk density of 1.35 g cm⁻³ and an organic carbon content of 10–19 g kg⁻¹. The predicted volumetric water contents are 0.33 m³ m⁻³ at 33 kPa (field capacity) and 0.21 m³ m⁻³ at 1500 kPa (wilting point). Total porosity, assuming a particle density of 2.65 g cm⁻³, is 0.49, and the drainable porosity (porosity minus field capacity) is therefore 0.16. These values determine the relationship between stored water and the depth of the perched water table under AWD (Chapter 4). Puddled paddy soils differ from the undisturbed soils that SoilGrids represents. For this reason the seepage–percolation rate, which is the most uncertain soil parameter, is varied in the sensitivity analysis rather than derived from texture.
