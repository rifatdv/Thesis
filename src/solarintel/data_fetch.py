"""Reproducible retrieval of public datasets for the Naogaon study point.

Sources (all public, no credentials):
  * NASA POWER (daily + hourly), community AG / RE  -- https://power.larc.nasa.gov
  * Open-Meteo Historical Weather API (ERA5 / ERA5-Land reanalysis)  -- https://open-meteo.com
  * ISRIC SoilGrids v2.0 REST API  -- https://rest.isric.org

Every download is written to data/raw/ and logged (URL, UTC timestamp, SHA-256, bytes)
in data/metadata/download_log.jsonl.  Raw files are never edited afterwards.

Usage:  python -m solarintel.data_fetch
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
META = ROOT / "data" / "metadata"

# Study point: Naogaon Sadar upazila vicinity (approximate town centre).
LAT, LON = 24.80, 88.93
START_YEAR, END_YEAR = 2001, 2025

DAILY_PARAMS = [
    "PRECTOTCORR", "ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN", "ALLSKY_KT",
    "T2M", "T2M_MAX", "T2M_MIN", "T2MDEW", "RH2M", "WS2M", "PS", "QV2M",
    "CLOUD_AMT",
]
HOURLY_PARAMS = ["ALLSKY_SFC_SW_DWN", "T2M", "WS2M"]


def _log(entry: dict) -> None:
    META.mkdir(parents=True, exist_ok=True)
    with open(META / "download_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def _get(url: str, params: dict, out: Path, retries: int = 4) -> Path:
    if out.exists():
        print(f"skip (exists): {out.name}")
        return out
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, timeout=180)
            r.raise_for_status()
            break
        except Exception as exc:  # noqa: BLE001
            print(f"retry {attempt + 1}: {exc}")
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f"failed: {url}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(r.content)
    _log({
        "file": str(out.relative_to(ROOT)).replace("\\", "/"),
        "url": r.url,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(r.content).hexdigest(),
        "bytes": len(r.content),
    })
    print(f"saved {out.name} ({len(r.content)} B)")
    return out


def fetch_power_daily() -> None:
    _get(
        "https://power.larc.nasa.gov/api/temporal/daily/point",
        {
            "parameters": ",".join(DAILY_PARAMS), "community": "AG",
            "latitude": LAT, "longitude": LON,
            "start": f"{START_YEAR}0101", "end": f"{END_YEAR}1231",
            "format": "JSON", "time-standard": "LST",
        },
        RAW / "nasa_power" / f"power_daily_{START_YEAR}_{END_YEAR}.json",
    )


def fetch_power_hourly() -> None:
    for y in range(START_YEAR, END_YEAR + 1):
        _get(
            "https://power.larc.nasa.gov/api/temporal/hourly/point",
            {
                "parameters": ",".join(HOURLY_PARAMS), "community": "RE",
                "latitude": LAT, "longitude": LON,
                "start": f"{y}0101", "end": f"{y}1231",
                "format": "JSON", "time-standard": "UTC",
            },
            RAW / "nasa_power" / "hourly_utc" / f"power_hourly_utc_{y}.json",
        )


def fetch_openmeteo_era5() -> None:
    _get(
        "https://archive-api.open-meteo.com/v1/archive",
        {
            "latitude": LAT, "longitude": LON,
            "start_date": f"{START_YEAR}-01-01", "end_date": f"{END_YEAR}-12-31",
            "daily": "precipitation_sum,shortwave_radiation_sum,et0_fao_evapotranspiration,"
                     "temperature_2m_max,temperature_2m_min",
            "timezone": "Asia/Dhaka", "models": "era5",
        },
        RAW / "open_meteo" / f"era5_daily_{START_YEAR}_{END_YEAR}.json",
    )


def fetch_soilgrids() -> None:
    params = [("lon", LON), ("lat", LAT)]
    for p in ["clay", "sand", "silt", "bdod", "soc", "phh2o", "wv0033", "wv1500"]:
        params.append(("property", p))
    for d in ["0-5cm", "5-15cm", "15-30cm", "30-60cm"]:
        params.append(("depth", d))
    params.append(("value", "mean"))
    _get("https://rest.isric.org/soilgrids/v2.0/properties/query", params,
         RAW / "soilgrids" / "soilgrids_point.json")


if __name__ == "__main__":
    fetch_power_daily()
    fetch_openmeteo_era5()
    try:
        fetch_soilgrids()
    except RuntimeError as e:
        print("SoilGrids unavailable:", e)
    fetch_power_hourly()
