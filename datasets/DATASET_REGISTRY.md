# DATASET REGISTRY — Solar Intelligence

Study period: 2015-01-01 to 2025-12-31. Study area: Naogaon District, Bangladesh (11 upazilas; boundary from
geoBoundaries/BBS). Simulation sites (upazila centroids): Porsha (24.992 N, 88.518 E; 38 m), Niamatpur
(24.828 N, 88.552 E; 23 m), Naogaon Sadar (24.811 N, 88.898 E; 13 m), Atrai (24.625 N, 88.988 E; 14 m).
Every file in `datasets/raw/` is logged in `datasets/metadata/download_log.jsonl` (URL, UTC time, SHA-256, bytes).
Acquisition code: `src/solarintel/acquire.py`; preprocessing: `src/solarintel/data.py`.
Retrieval date for all sources: 2026-11-24. Classification: **M** mandatory, **S** supplementary, **O** optional, **U** unavailable.

| # | Source | Class | Status | Scientific purpose in this study |
|---|---|---|---|---|
| 1 | NASA POWER (daily AG, hourly RE) | M | Acquired | Hourly irradiance/temperature/wind for PV; daily irradiance target; operational forecast predictors |
| 2 | CHIRPS v3 monthly (0.05°) | M | Acquired | Station-blended monthly rainfall totals; scales daily reference rainfall |
| 3 | ERA5 (0.25°) via Open-Meteo | M | Acquired | Daily rainfall timing, 10-m wind; idealised forecast predictors |
| 4 | ERA5-Land (0.1°) via Open-Meteo | M | Partially usable | Temperature, dew point, humidity, soil moisture (0–7, 7–28, 28–100 cm); precipitation, radiation and wind are **null** in Open-Meteo's ERA5-Land archive |
| 5 | SoilGrids 2.0 (250 m) | M | Acquired (texture, BD, SOC) | Soil texture/bulk density/organic carbon → Saxton–Rawls hydraulic parameters; water-retention layers not in 'latest' (HTTP 404) |
| 6 | NASA SMAP | S | **U** | Requires NASA Earthdata login (not available); ERA5-Land soil moisture used instead, labelled as model estimate |
| 7 | Open-Meteo Previous Runs (ECMWF IFS 0.25°, GFS) | M | Acquired 2024–2025 | Archived operational NWP forecasts, lead 1–7 d, test period; ECMWF archive starts 2024-02-04 |
| 8 | BAMIS crop-weather calendars (Rajshahi region incl. Naogaon) | M | Acquired (PDF) | Transplanting, heading, flowering, harvest weeks; phase water requirement; total duration |
| 9 | BRRI (Rice Knowledge Bank) | S | **U (quality)** | Pages retrieved contained injected spam and no variety content; not used |
| 10 | FAO-56 (chapters 2, 3, 6, 8) | M | Acquired (HTML) | Penman–Monteith ET0; rice Kc (1.05/1.20/0.90–0.60); stage lengths; rooting depth 0.5–1.0 m; p = 0.20 |
| 11 | BWDB groundwater (hydrology portal) | S | **U** | Portal requires login; groundwater depth treated as scenario (6–25 m) |
| 12 | BMDA irrigation portal | S | **U** | irrigation.bmdabd.com did not resolve (DNS) on retrieval date |
| 13 | BBS agricultural statistics | O | Not used (U) | Yearbook not machine-accessible from bbs.gov.bd at retrieval; boundaries of BBS origin used via geoBoundaries |
| 14 | SREDA National Database of RE | S | Acquired (HTML) | National SIP statistics: 3,467 pumps, 59.34 MWp; agency averages used to contextualise sizing |
| 15 | IDCOL Solar Irrigation Program | S | Acquired (HTML) | Programme scale (1,515 pumps, ~40 MWp by March 2021) |
| 16 | geoBoundaries ADM2/ADM3 (BBS/OCHA) | M | Acquired | District/upazila boundaries, centroids, map |
| 17 | Copernicus DEM (Open-Meteo elevation API) | S | Acquired | Elevation of upazila centroids (site selection, ET0 pressure) |
| 18 | CEC module database (pvlib) | M | Bundled | Real PV module (Jinko JKM400M-72L, 400.3 W) for panel count |

## Native resolution and independence
- NASA POWER solar (~1°) is **identical** at all four sites (verified: correlation 1.0000, equal values). POWER meteorology
  (MERRA-2 0.5°×0.625°) is identical for Porsha, Niamatpur and Naogaon Sadar; Atrai lies in a different cell.
  Irradiance-driven quantities (PV yield, pump capacity) are therefore one district-scale series, not four.
- ERA5 (0.25°): sites map to distinct or shared cells as recorded in `datasets/processed/site_grid_cells.csv`.
- CHIRPS (0.05°) and SoilGrids (250 m): distinct values per site.
- Statistical inference on scheduling outcomes clusters by season-year (sites in the same season-year are not independent).

## Latency (relevant for operational forecasting)
- CHIRPS: preliminary ≈ 2 days, final ≈ 3 weeks (Funk et al. 2015). Used only as monthly reference, never as a predictor.
- ERA5-Land: 2–3 month delay (Muñoz-Sabater et al. 2021) → excluded from operational predictors.
- NASA POWER: "within several days of real time" (POWER methodology page) → operational predictors lagged by an assumed 3 days (sensitivity 1–7 d).
- Archived NWP: issued forecasts; lead k uses the run issued k days before the valid day (Open-Meteo `previous_dayK`).

## Derived datasets (datasets/processed)
- `daily_<site>.csv`: harmonised daily table per site (sources and units in column names; see data.py docstring).
- Reference rainfall `rain_ref`: ERA5 daily timing rescaled to CHIRPS v3 monthly totals at the site pixel; flag column
  `rain_ref_flag` (scaled / even_split / no_chirps).
- Reference ET0 `et0`: FAO-56 Penman–Monteith from ERA5-Land Tmax/Tmin/dew point, ERA5 10-m wind (→ 2 m, FAO-56 Eq. 47) and POWER irradiance.

## Measured coverage and quality (auto-generated by experiments/e01_data.py)

### Coverage per site and source (missing = any listed variable missing)

| site          | source              | start      | end        |   days |   missing_pct |
|:--------------|:--------------------|:-----------|:-----------|-------:|--------------:|
| Porsha        | NASA POWER          | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Porsha        | ERA5                | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Porsha        | ERA5-Land           | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Porsha        | CHIRPS v3 (monthly) | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Porsha        | Derived             | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Niamatpur     | NASA POWER          | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Niamatpur     | ERA5                | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Niamatpur     | ERA5-Land           | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Niamatpur     | CHIRPS v3 (monthly) | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Niamatpur     | Derived             | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Naogaon Sadar | NASA POWER          | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Naogaon Sadar | ERA5                | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Naogaon Sadar | ERA5-Land           | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Naogaon Sadar | CHIRPS v3 (monthly) | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Naogaon Sadar | Derived             | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Atrai         | NASA POWER          | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Atrai         | ERA5                | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Atrai         | ERA5-Land           | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Atrai         | CHIRPS v3 (monthly) | 2015-01-01 | 2025-12-31 |   4018 |             0 |
| Atrai         | Derived             | 2015-01-01 | 2025-12-31 |   4018 |             0 |

### Reference-rainfall flags (days)

| rain_ref_flag   |   Porsha |   Niamatpur |   Naogaon Sadar |   Atrai |
|:----------------|---------:|------------:|----------------:|--------:|
| scaled          |     3899 |        3836 |            3896 |    3896 |
| even_split      |      119 |         182 |             122 |     122 |

### Site grid cells

| site          |    lat |    lon |   elev_m | power_point      | era5_grid     | era5land_grid          |   chirps_col |   chirps_row |
|:--------------|-------:|-------:|---------:|:-----------------|:--------------|:-----------------------|-------------:|-------------:|
| Porsha        | 24.992 | 88.518 |       38 | [88.518, 24.992] | (25.0, 88.5)  | (25.0, 88.5)           |            4 |            6 |
| Niamatpur     | 24.828 | 88.552 |       23 | [88.552, 24.828] | (24.75, 88.5) | (24.800003, 88.600006) |            5 |            9 |
| Naogaon Sadar | 24.811 | 88.898 |       13 | [88.898, 24.811] | (24.75, 89.0) | (24.800003, 88.899994) |           11 |            9 |
| Atrai         | 24.625 | 88.988 |       14 | [88.988, 24.625] | (24.75, 89.0) | (24.599998, 89.0)      |           13 |           13 |
