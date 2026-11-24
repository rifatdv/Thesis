"""Loading, quality control and harmonisation of raw datasets into per-site daily tables.

Reference daily rainfall ("rain_ref"): ERA5-Land daily totals rescaled month by month so that each month sums to
the CHIRPS v3 monthly total at the site's 0.05° pixel (station-blended). Where ERA5-Land has < 0.1 mm in a month
but CHIRPS has rain, the CHIRPS total is spread evenly over the month (same rule as the CHIRPS v3 daily readme).
Reference ET0 ("et0"): FAO-56 Penman-Monteith from ERA5-Land Tmax/Tmin/dew point/10-m wind (-> 2 m) and
NASA POWER all-sky shortwave irradiance (satellite-derived, CERES).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .acquire import SITES, slug, upazila_centroids
from .et0 import et0_pm, svp, wind_2m

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "datasets" / "raw"
PROC = ROOT / "datasets" / "processed"
START, END = "2015-01-01", "2025-12-31"


def elevations() -> dict:
    e = json.loads((RAW / "elevation" / "upazila_centroids_copernicus_dem.json").read_text())["elevation"]
    o = json.loads((RAW / "elevation" / "upazila_order.json").read_text())
    return dict(zip(o, e))


@lru_cache(maxsize=None)
def power_daily(site: str) -> pd.DataFrame:
    d = json.loads((RAW / "nasa_power" / f"daily_{slug(site)}.json").read_text())
    df = pd.DataFrame(d["properties"]["parameter"]).replace(-999.0, np.nan)
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    df.attrs["power_lonlat"] = d["geometry"]["coordinates"]
    return df.rename(columns={"PRECTOTCORR": "rain_power", "ALLSKY_SFC_SW_DWN": "rs_power",
                              "CLRSKY_SFC_SW_DWN": "rs_clear_power", "ALLSKY_KT": "kt", "T2M": "t2m_power",
                              "T2M_MAX": "tmax_power", "T2M_MIN": "tmin_power", "T2MDEW": "tdew_power",
                              "RH2M": "rh_power", "WS2M": "u2_power", "PS": "ps", "QV2M": "qv", "CLOUD_AMT": "cloud"})


@lru_cache(maxsize=None)
def power_hourly(site: str) -> pd.DataFrame:
    fr = []
    for f in sorted((RAW / "nasa_power" / "hourly").glob(f"hourly_{slug(site)}_*.json")):
        fr.append(pd.DataFrame(json.loads(f.read_text())["properties"]["parameter"]))
    df = pd.concat(fr).replace(-999.0, np.nan)
    df.index = pd.to_datetime(df.index, format="%Y%m%d%H").tz_localize("UTC")
    df = df[~df.index.duplicated()].sort_index()
    return df.rename(columns={"ALLSKY_SFC_SW_DWN": "ghi", "CLRSKY_SFC_SW_DWN": "ghi_clear", "T2M": "tair", "WS2M": "wind"})


@lru_cache(maxsize=None)
def era5land_daily(site: str) -> pd.DataFrame:
    d = json.loads((RAW / "era5_land" / f"daily_{slug(site)}.json").read_text())
    df = pd.DataFrame(d["daily"])
    df.index = pd.to_datetime(df.pop("time"))
    units = d["daily_units"]
    df.attrs["units"] = units
    df.attrs["grid"] = (d["latitude"], d["longitude"])
    out = df.rename(columns={"precipitation_sum": "rain_e5l", "temperature_2m_max": "tmax", "temperature_2m_min": "tmin",
                             "temperature_2m_mean": "tmean", "shortwave_radiation_sum": "rs_e5l",
                             "et0_fao_evapotranspiration": "et0_openmeteo", "relative_humidity_2m_mean": "rh",
                             "dew_point_2m_mean": "tdew", "wind_speed_10m_mean": "u10"})
    if units.get("wind_speed_10m_mean") == "km/h":
        out["u10"] = out["u10"] / 3.6
    return out


@lru_cache(maxsize=None)
def era5_daily(site: str) -> pd.DataFrame:
    d = json.loads((RAW / "era5" / f"daily_{slug(site)}.json").read_text())
    df = pd.DataFrame(d["daily"])
    df.index = pd.to_datetime(df.pop("time"))
    df.attrs["grid"] = (d["latitude"], d["longitude"])
    assert d["daily_units"]["wind_speed_10m_mean"] == "m/s"
    return df.rename(columns={"precipitation_sum": "rain_era5", "shortwave_radiation_sum": "rs_era5",
                              "wind_speed_10m_mean": "u10", "et0_fao_evapotranspiration": "et0_openmeteo_era5"})


@lru_cache(maxsize=None)
def era5land_soil(site: str) -> pd.DataFrame:
    d = json.loads((RAW / "era5_land" / f"hourly_{slug(site)}.json").read_text())
    df = pd.DataFrame(d["hourly"])
    df.index = pd.to_datetime(df.pop("time"))
    return df.resample("D").mean().rename(columns=lambda c: c.replace("soil_moisture_", "sm_"))


@lru_cache(maxsize=1)
def chirps_monthly_stack():
    files = sorted((RAW / "chirps_v3" / "monthly").glob("chirps-v3.0.*_naogaon.npz"))
    months, arrs, tr = [], [], None
    for f in files:
        z = np.load(f)
        y, m = f.name.split(".")[2], f.name.split(".")[3][:2]
        months.append(pd.Timestamp(f"{y}-{m}-01"))
        arrs.append(z["precip_mm"].astype(float))
        tr = z["transform"]
    return pd.DatetimeIndex(months), np.stack(arrs), tr


def chirps_monthly(lat: float, lon: float) -> pd.Series:
    months, arr, tr = chirps_monthly_stack()
    a, b, c, d, e, f = tr  # affine: x = a*col + b*row + c ; y = d*col + e*row + f
    col = int((lon - c) / a)
    row = int((lat - f) / e)
    s = pd.Series(arr[:, row, col], index=months)
    return s.where(s >= 0)


def reference_rain(e5l_daily: pd.Series, chirps_m: pd.Series) -> tuple[pd.Series, pd.Series]:
    out = e5l_daily.copy().astype(float)
    flag = pd.Series("scaled", index=out.index)
    for mstart, tot in chirps_m.dropna().items():
        idx = (out.index >= mstart) & (out.index < mstart + pd.offsets.MonthBegin(1))
        e = out[idx].sum()
        if e >= 0.1:
            out[idx] = out[idx] * tot / e
        else:
            out[idx] = tot / idx.sum()
            flag[idx] = "even_split"
    missing = ~out.index.to_period("M").to_timestamp().isin(chirps_m.dropna().index)
    out[missing] = np.nan
    flag[missing] = "no_chirps"
    return out, flag


SOIL_FACTORS = {"clay": 10, "sand": 10, "silt": 10, "bdod": 100, "soc": 10, "wv0033": 1000, "wv1500": 1000}
SOIL_UNITS = {"clay": "%", "sand": "%", "silt": "%", "bdod": "g cm-3", "soc": "g kg-1", "wv0033": "m3 m-3",
              "wv1500": "m3 m-3"}


def saxton_rawls(sand_frac: float, clay_frac: float, om_pct: float) -> dict:
    """Saxton & Rawls (2006) pedotransfer functions (their Table 1, Eqs. 1-3, 5): theta_wp (1500 kPa),
    theta_fc (33 kPa) and theta_sat. S, C as decimal fractions; OM in % by weight."""
    S, C, OM = sand_frac, clay_frac, om_pct
    t1500t = -0.024 * S + 0.487 * C + 0.006 * OM + 0.005 * S * OM - 0.013 * C * OM + 0.068 * S * C + 0.031
    t1500 = t1500t + (0.14 * t1500t - 0.02)
    t33t = -0.251 * S + 0.195 * C + 0.011 * OM + 0.006 * S * OM - 0.027 * C * OM + 0.452 * S * C + 0.299
    t33 = t33t + (1.283 * t33t ** 2 - 0.374 * t33t - 0.015)
    ts33t = 0.278 * S + 0.034 * C + 0.022 * OM - 0.018 * S * OM - 0.027 * C * OM - 0.584 * S * C + 0.078
    ts33 = ts33t + (0.636 * ts33t - 0.107)
    tsat = t33 + ts33 - 0.097 * S + 0.043
    return {"theta_wp": t1500, "theta_fc": t33, "theta_sat": tsat}


def soil_table() -> pd.DataFrame:
    """SoilGrids 2.0 site properties (0-30 cm thickness-weighted means, conventional units) and hydraulic
    parameters from Saxton & Rawls (2006); SoilGrids 'latest' provides no water-retention layers (HTTP 404)."""
    raw = json.loads((RAW / "soilgrids" / "sites_point_values.json").read_text())
    w = {"0-5cm": 5, "5-15cm": 10, "15-30cm": 15}
    rows = {}
    for site in SITES:
        r = {}
        for prop, fac in SOIL_FACTORS.items():
            if f"{prop}_0-5cm_mean" in raw:
                r[prop] = sum(raw[f"{prop}_{d}_mean"][site] / fac * wt for d, wt in w.items()) / 30.0
        r["om_pct"] = r["soc"] / 10 * 1.724            # SOC g/kg -> % ; van Bemmelen factor 1.724
        r.update(saxton_rawls(r["sand"] / 100, r["clay"] / 100, r["om_pct"]))
        r["porosity_bd"] = 1 - r["bdod"] / 2.65        # cross-check from bulk density
        rows[site] = r
    return pd.DataFrame(rows).T


def soil_params(site: str, **kw):
    from .config import BUND_MM, SP_MM_D, ZR_MM
    from .paddy import SoilParams
    t = soil_table().loc[site]
    return SoilParams(theta_sat=float(t.theta_sat), theta_fc=float(t.theta_fc), theta_wp=float(t.theta_wp),
                      zr_mm=kw.get("zr_mm", ZR_MM), sp_mm_d=kw.get("sp_mm_d", SP_MM_D), bund_mm=kw.get("bund_mm", BUND_MM))


def build_site(site: str) -> pd.DataFrame:
    lat, lon = upazila_centroids()[site]
    elev = elevations()[site]
    p = power_daily(site)
    e = era5land_daily(site).drop(columns=["rain_e5l", "rs_e5l", "et0_openmeteo", "u10"])  # null in source
    df = e.join(era5_daily(site), how="outer").join(p, how="outer").loc[START:END]
    chm = chirps_monthly(lat, lon)
    df["chirps_month_mm"] = chm.reindex(df.index.to_period("M").to_timestamp()).to_numpy()
    df["rain_ref"], df["rain_ref_flag"] = reference_rain(df["rain_era5"], chm)
    ea = svp(df["tdew"])
    df["u2"] = wind_2m(df["u10"], 10.0)
    df["et0"] = et0_pm(df["tmax"], df["tmin"], df["rs_power"], df["u2"], ea, df.index.dayofyear, lat, elev)
    sm = era5land_soil(site)
    df = df.join(sm, how="left")
    df.attrs.update({"site": site, "lat": lat, "lon": lon, "elev": elev})
    return df


def build_all():
    PROC.mkdir(parents=True, exist_ok=True)
    for s in SITES:
        df = build_site(s)
        df.to_csv(PROC / f"daily_{slug(s)}.csv", index_label="date")
        print(s, df.shape, "missing:", {k: int(v) for k, v in df.isna().sum().items() if v})


if __name__ == "__main__":
    build_all()
