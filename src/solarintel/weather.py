"""Load raw public datasets into tidy pandas objects (no gap filling without flagging)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"

RENAME = {
    "PRECTOTCORR": "rain", "ALLSKY_SFC_SW_DWN": "rs", "CLRSKY_SFC_SW_DWN": "rs_clear",
    "ALLSKY_KT": "kt", "T2M": "tmean", "T2M_MAX": "tmax", "T2M_MIN": "tmin", "T2MDEW": "tdew",
    "RH2M": "rh", "WS2M": "u2", "PS": "ps", "QV2M": "qv", "CLOUD_AMT": "cloud",
}


@lru_cache(maxsize=1)
def power_daily() -> pd.DataFrame:
    """NASA POWER daily, rs in MJ m-2 d-1, rain mm d-1. Fill value -999 -> NaN."""
    d = json.loads((RAW / "nasa_power" / "power_daily_2001_2025.json").read_text())
    df = pd.DataFrame(d["properties"]["parameter"])
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    df = df.replace(-999.0, np.nan).rename(columns=RENAME)
    df.index.name = "date"
    return df


@lru_cache(maxsize=1)
def power_hourly_utc() -> pd.DataFrame:
    """NASA POWER hourly (UTC; label = start of hour). ghi W m-2 (=Wh m-2 per hour)."""
    frames = []
    for f in sorted((RAW / "nasa_power" / "hourly_utc").glob("power_hourly_utc_*.json")):
        d = json.loads(f.read_text())
        frames.append(pd.DataFrame(d["properties"]["parameter"]))
    df = pd.concat(frames)
    df.index = pd.to_datetime(df.index, format="%Y%m%d%H").tz_localize("UTC")
    df = df.replace(-999.0, np.nan).rename(columns={"ALLSKY_SFC_SW_DWN": "ghi", "T2M": "tair", "WS2M": "wind"})
    return df[~df.index.duplicated()].sort_index()


@lru_cache(maxsize=1)
def era5_daily() -> pd.DataFrame:
    d = json.loads((RAW / "open_meteo" / "era5_daily_2001_2025.json").read_text())
    df = pd.DataFrame(d["daily"])
    df.index = pd.to_datetime(df.pop("time"))
    df.index.name = "date"
    return df.rename(columns={"precipitation_sum": "rain", "shortwave_radiation_sum": "rs",
                              "et0_fao_evapotranspiration": "et0"})


def qc_report() -> dict:
    d, h = power_daily(), power_hourly_utc()
    return {
        "daily_rows": len(d), "daily_start": str(d.index.min().date()), "daily_end": str(d.index.max().date()),
        "daily_missing": {k: int(v) for k, v in d.isna().sum().items() if v},
        "hourly_rows": len(h), "hourly_missing": {k: int(v) for k, v in h.isna().sum().items()},
        "hourly_negative_ghi": int((h["ghi"] < 0).sum()),
    }
