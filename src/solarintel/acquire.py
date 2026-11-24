"""Reproducible acquisition of all time-series and point datasets (2015-01-01 .. 2025-12-31).

Every file written to datasets/raw/ is logged in datasets/metadata/download_log.jsonl with URL, UTC time,
SHA-256 and size. Existing files are never overwritten (re-running resumes).

Usage:  PYTHONPATH=src python -m solarintel.acquire [all|power|era5land|chirps|soil|nwp|elev|docs]
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "datasets" / "raw"
META = ROOT / "datasets" / "metadata"
UA = {"User-Agent": "SolarIntelligenceThesis/1.0 (academic research; non-commercial)"}
START, END = "2015-01-01", "2025-12-31"


def upazila_centroids() -> dict[str, tuple[float, float]]:
    """Centroids (lat, lon) of Naogaon's 11 upazilas from geoBoundaries ADM3 (BBS/OCHA)."""
    from shapely.geometry import shape
    g2 = json.loads((RAW / "boundaries" / "geoBoundaries-BGD-ADM2_simplified.geojson").read_text())
    nao = shape(next(f for f in g2["features"] if f["properties"]["shapeName"] == "Naogaon")["geometry"])
    g3 = json.loads((RAW / "boundaries" / "geoBoundaries-BGD-ADM3_simplified.geojson").read_text())
    out = {}
    for f in g3["features"]:
        s = shape(f["geometry"])
        if nao.buffer(-0.01).intersects(s.representative_point()):
            c = s.centroid
            out[f["properties"]["shapeName"]] = (round(c.y, 3), round(c.x, 3))
    return dict(sorted(out.items()))


SITES = ["Porsha", "Niamatpur", "Naogaon Sadar", "Atrai"]  # simulation sites (selection justified in thesis)


def _log(entry: dict) -> None:
    META.mkdir(parents=True, exist_ok=True)
    with open(META / "download_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def get(url: str, params, out: Path, retries: int = 5, verify: bool = True, timeout: int = 240) -> Path | None:
    if out.exists() and out.stat().st_size > 0:
        return out
    last = None
    n429 = 0
    a = 0
    while a < retries:
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout, verify=verify)
            if r.status_code == 429 and n429 < 8:   # quota exhausted: wait patiently, do not count as a retry
                n429 += 1
                last = f"HTTP 429 (rate limit) x{n429}"
                print("429 rate limit; waiting 10 min", out.name)
                time.sleep(600); continue
            a += 1
            r.raise_for_status()
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(r.content)
            _log({"file": str(out.relative_to(ROOT)).replace("\\", "/"), "url": r.url,
                  "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "sha256": hashlib.sha256(r.content).hexdigest(), "bytes": len(r.content),
                  "tls_verified": verify})
            print("saved", out.relative_to(ROOT))
            return out
        except Exception as exc:  # noqa: BLE001
            last = exc
            a += 1
            time.sleep(5 * a)
    print("FAILED", url, last)
    _log({"file": str(out.relative_to(ROOT)).replace("\\", "/"), "url": url, "status": f"FAILED: {last}"[:300],
          "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return None


def slug(name: str) -> str:
    return name.lower().replace(" ", "_")


# ---------------------------------------------------------------- NASA POWER (MERRA-2 + CERES)
POWER_DAILY = ["PRECTOTCORR", "ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN", "ALLSKY_KT", "T2M", "T2M_MAX", "T2M_MIN",
               "T2MDEW", "RH2M", "WS2M", "PS", "QV2M", "CLOUD_AMT"]


def power():
    for name in SITES:
        lat, lon = upazila_centroids()[name]
        get("https://power.larc.nasa.gov/api/temporal/daily/point",
            {"parameters": ",".join(POWER_DAILY), "community": "AG", "latitude": lat, "longitude": lon,
             "start": START.replace("-", ""), "end": END.replace("-", ""), "format": "JSON", "time-standard": "LST"},
            RAW / "nasa_power" / f"daily_{slug(name)}.json")
        for y in range(2015, 2026):
            get("https://power.larc.nasa.gov/api/temporal/hourly/point",
                {"parameters": "ALLSKY_SFC_SW_DWN,CLRSKY_SFC_SW_DWN,T2M,WS2M", "community": "RE", "latitude": lat,
                 "longitude": lon, "start": f"{y}0101", "end": f"{y}1231", "format": "JSON", "time-standard": "UTC"},
                RAW / "nasa_power" / "hourly" / f"hourly_{slug(name)}_{y}.json")


# ---------------------------------------------------------------- ERA5-Land via Open-Meteo archive
ERA5L_DAILY = ("precipitation_sum,temperature_2m_max,temperature_2m_min,temperature_2m_mean,"
               "shortwave_radiation_sum,et0_fao_evapotranspiration,relative_humidity_2m_mean,"
               "dew_point_2m_mean,wind_speed_10m_mean")
ERA5L_HOURLY = "soil_moisture_0_to_7cm,soil_moisture_7_to_28cm,soil_moisture_28_to_100cm"


def era5land():
    for name, (lat, lon) in upazila_centroids().items():
        for kind, var in (("daily", ERA5L_DAILY), ("hourly", ERA5L_HOURLY)):
            get("https://archive-api.open-meteo.com/v1/archive",
                {"latitude": lat, "longitude": lon, "start_date": START, "end_date": END, kind: var,
                 "models": "era5_land", "timezone": "Asia/Dhaka"},
                RAW / "era5_land" / f"{kind}_{slug(name)}.json")
            time.sleep(2)


def era5():
    """ERA5 (0.25°) daily precipitation, shortwave and 10-m wind: Open-Meteo's ERA5-Land archive returns null
    for these variables (checked 2026-11-24), so they are taken from ERA5."""
    cs = upazila_centroids()
    order = SITES + [u for u in cs if u not in SITES]   # simulation sites first
    for name in order:
        lat, lon = cs[name]
        get("https://archive-api.open-meteo.com/v1/archive",
            {"latitude": lat, "longitude": lon, "start_date": START, "end_date": END,
             "daily": "precipitation_sum,shortwave_radiation_sum,wind_speed_10m_mean,et0_fao_evapotranspiration",
             "models": "era5", "timezone": "Asia/Dhaka", "wind_speed_unit": "ms"},
            RAW / "era5" / f"daily_{slug(name)}.json")
        time.sleep(2)


# ---------------------------------------------------------------- CHIRPS v3 monthly (COG window reads)
def chirps():
    import numpy as np
    import rasterio
    from rasterio.windows import from_bounds
    opts = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".cog",
                GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="10", GDAL_HTTP_USERAGENT=UA["User-Agent"])
    out = RAW / "chirps_v3" / "monthly"
    out.mkdir(parents=True, exist_ok=True)
    bounds = (88.30, 24.45, 89.25, 25.30)  # Naogaon district + margin (lon_min, lat_min, lon_max, lat_max)
    for y in range(2015, 2026):
        for m in range(1, 13):
            f = out / f"chirps-v3.0.{y}.{m:02d}_naogaon.npz"
            if f.exists():
                continue
            url = f"https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/chirps-v3.0.{y}.{m:02d}.cog"
            for a in range(5):
                try:
                    with rasterio.Env(**opts), rasterio.open("/vsicurl/" + url) as src:
                        w = from_bounds(*bounds, src.transform)
                        arr = src.read(1, window=w)
                        tr = src.window_transform(w)
                    np.savez_compressed(f, precip_mm=arr, transform=np.array(tr)[:6], nodata=np.array(-9999.0))
                    data = f.read_bytes()
                    _log({"file": str(f.relative_to(ROOT)).replace("\\", "/"), "url": url,
                          "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                          "note": "window subset of global COG, bounds " + str(bounds)})
                    print("saved", f.name, arr.shape)
                    break
                except Exception as exc:  # noqa: BLE001
                    print("retry", y, m, exc); time.sleep(20 * (a + 1))
            time.sleep(3)  # be polite to the CHC server


# ---------------------------------------------------------------- SoilGrids 2.0
def soil():
    """SoilGrids 2.0 point values read from ISRIC's public VRT/COG files (REST API timed out repeatedly).
    Values are stored raw (mapped units, before conversion factors) with their scale documented."""
    import rasterio
    from rasterio.warp import transform
    opts = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="10")
    out = RAW / "soilgrids" / "sites_point_values.json"
    res = json.loads(out.read_text()) if out.exists() else {}
    cs = upazila_centroids()
    lats, lons = [cs[s][0] for s in SITES], [cs[s][1] for s in SITES]
    for prop in ["clay", "sand", "silt", "bdod", "soc", "wv0033", "wv1500"]:
        for depth in ["0-5cm", "5-15cm", "15-30cm"]:
            key = f"{prop}_{depth}_mean"
            if key in res:
                continue
            url = f"https://files.isric.org/soilgrids/latest/data/{prop}/{key}.vrt"
            with rasterio.Env(**opts), rasterio.open("/vsicurl/" + url) as src:
                xs, ys = transform("EPSG:4326", src.crs, lons, lats)
                vals = [int(v[0]) for v in src.sample(list(zip(xs, ys)))]
            res[key] = dict(zip(SITES, vals))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(res, indent=1))
            _log({"file": str(out.relative_to(ROOT)).replace("\\", "/"), "url": url, "layer": key,
                  "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "values_raw": res[key],
                  "units_note": "SoilGrids mapped units: clay/sand/silt g/kg; bdod cg/cm3; soc dg/kg; wv0033/wv1500 10^-3 cm3/cm3"})
            print("soil", key, res[key])


# ---------------------------------------------------------------- archived NWP forecasts (Open-Meteo Previous Runs)
NWP_MODELS = ["ecmwf_ifs025", "gfs_seamless"]


def nwp():
    leads = range(1, 8)
    hourly = ",".join([f"precipitation_previous_day{k}" for k in leads] +
                      [f"shortwave_radiation_previous_day{k}" for k in leads])
    for name in SITES:
        lat, lon = upazila_centroids()[name]
        for model in NWP_MODELS:
            for y in (2024, 2025):
                get("https://previous-runs-api.open-meteo.com/v1/forecast",
                    {"latitude": lat, "longitude": lon, "start_date": f"{y}-01-01", "end_date": f"{y}-12-31",
                     "hourly": hourly, "models": model, "timezone": "Asia/Dhaka"},
                    RAW / "nwp_previous_runs" / f"{model}_{slug(name)}_{y}.json", timeout=400)
                time.sleep(3)


def elev():
    cs = upazila_centroids()
    get("https://api.open-meteo.com/v1/elevation",
        {"latitude": ",".join(str(v[0]) for v in cs.values()), "longitude": ",".join(str(v[1]) for v in cs.values())},
        RAW / "elevation" / "upazila_centroids_copernicus_dem.json")
    (RAW / "elevation" / "upazila_order.json").write_text(json.dumps(list(cs.keys())))


# ---------------------------------------------------------------- reference documents (saved as fetched)
DOCS = {
    "fao56_ch2_penman_monteith.htm": "https://www.fao.org/4/x0490e/x0490e06.htm",
    "fao56_ch3_meteorological_data.htm": "https://www.fao.org/4/x0490e/x0490e07.htm",
    "fao56_ch6_single_kc.htm": "https://www.fao.org/4/x0490e/x0490e0b.htm",
    "brri_awd.htm": "http://knowledgebank-brri.org/alternat-wetting-and-drying-awd-method/",
    "brri_varieties.htm": "http://knowledgebank-brri.org/brri-rice-varieties/",
    "brri_aman_varieties.htm": "http://knowledgebank-brri.org/brri-rice-varieties/aman-rice-varieties/",
    "brri_boro_varieties.htm": "http://knowledgebank-brri.org/brri-rice-varieties/boro-rice-varieties/",
    "brri_aus_varieties.htm": "http://knowledgebank-brri.org/brri-rice-varieties/aus-rice-varieties/",
    "bamis_calendar.htm": "https://www.bamis.gov.bd/calendar/",
    "bamis_calendar_2.htm": "https://www.bamis.gov.bd/calendar/2/",
    "bamis_calendar_3.htm": "https://www.bamis.gov.bd/calendar/3/",
    "bamis_district_major_crops.htm": "https://www.bamis.gov.bd/page/district-wise-major-crops/",
    "idcol_solar_irrigation.htm": "https://idcol.org/home/solar_ir",
    "sreda_ndre_home.htm": "https://ndre.sreda.gov.bd/",
    "bmda_irrigation_portal.htm": "http://irrigation.bmdabd.com/",
    "bwdb_hydrology_home.htm": "http://www.hydrology.bwdb.gov.bd/",
    "power_docs_methodology.htm": "https://power.larc.nasa.gov/docs/methodology/",
    "chirps_v3_daily_readme.txt": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/readme.txt",
    "chirps_v3_readme.txt": "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/README-CHIRPSv3.0.txt",
}


def docs():
    for fn, url in DOCS.items():
        get(url, None, RAW / "documents" / fn, verify=not url.startswith("https://bbs") and "bmda.gov.bd" not in url)
        time.sleep(1)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    steps = {"elev": elev, "soil": soil, "power": power, "era5land": era5land, "era5": era5, "nwp": nwp, "docs": docs, "chirps": chirps}
    for k, fn in steps.items():
        if what in ("all", k):
            print("==", k); fn()
