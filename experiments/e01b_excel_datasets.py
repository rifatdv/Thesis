"""Stage 4b: human-readable Excel workbooks of every acquired dataset + checksum-verified Parquet equivalents.

Excel never replaces the raw scientific files (datasets/raw, unchanged) or the frozen processed CSVs. Every workbook has
the sheets: Dataset (one or more), Metadata, Data_Dictionary, Source_Information, Data_Quality_Summary.
Each Dataset sheet is also written to datasets/excel/parquet/<workbook>__<sheet>.parquet. After writing, every Dataset
sheet is read back from Excel and compared exactly (values, NaN positions, timestamps) with the source frame and the
Parquet copy; results -> datasets/excel/excel_verification.json (exit code 1 on any mismatch).

Data categories (CLAUDE.md / user instruction): Observed | Satellite-derived | Reanalysis | Archived forecast |
Estimated parameter | Scenario assumption | Derived variable. No in-situ observed series was publicly obtainable
(BWDB/BMDA/SMAP-Earthdata unavailable, DATASET_REGISTRY rows 6, 11, 12), so no sheet is labelled "Observed".
Missing values are empty cells; NASA POWER fill value -999 is converted to empty and counted.
"""
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel import config as C  # noqa: E402
from solarintel.acquire import SITES, slug, upazila_centroids  # noqa: E402
from solarintel.data import (PROC, RAW, SOIL_FACTORS, SOIL_UNITS, chirps_monthly_stack, elevations,  # noqa: E402
                             soil_table)
from solarintel.pump import Pump  # noqa: E402
from solarintel.pv import MODULE_NAME, PVConfig, module  # noqa: E402

XL = ROOT / "datasets" / "excel"; PQ = XL / "parquet"

# openpyxl serialises numbers with "%.16g", which drops the 17th significant digit of some float64 values (relative
# error <= 4e-16). Use the shortest exact round-trip representation (repr) so Excel stores the identical double.
import math  # noqa: E402
import openpyxl.cell._writer as _xw  # noqa: E402
_orig_safe = _xw.safe_string


def _exact_safe_string(value):
    if isinstance(value, float) and math.isfinite(value):
        return repr(value)
    return _orig_safe(value)


_xw.safe_string = _exact_safe_string
XL.mkdir(parents=True, exist_ok=True); PQ.mkdir(parents=True, exist_ok=True)
NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")
EXCEL_MAX_ROWS = 1_048_575
CENT = upazila_centroids()
UPAZILAS = sorted(CENT)
LOC = {u: f"U{i + 1:02d}" for i, u in enumerate(UPAZILAS)}           # location IDs (alphabetical upazila order)
STUDY = {s: f"S{i + 1}" for i, s in enumerate(SITES)}                # registered simulation sites (PROTOCOL §5)
ELEV = elevations()
LOG = [json.loads(line) for line in open(ROOT / "datasets" / "metadata" / "download_log.jsonl", encoding="utf-8")]
RAWSHA = json.load(open(ROOT / "datasets" / "metadata" / "raw_sha256.json"))["files"]


def loc_cols(u):
    return {"location_id": LOC[u], "study_site_id": STUDY.get(u), "upazila": u,
            "centroid_lat": round(CENT[u][0], 4), "centroid_lon": round(CENT[u][1], 4), "centroid_elev_m": ELEV[u]}


def raw_files(prefix):
    return {k: v for k, v in RAWSHA.items() if k.startswith(prefix)}


def first_log(prefix):
    for e in LOG:
        if e.get("file", "").replace("\\", "/").startswith("datasets/raw/" + prefix):
            return e
    return {}


def quality(df: pd.DataFrame, sheet: str, keys=("location_id",)) -> pd.DataFrame:
    rows = []
    num = df.select_dtypes("number")
    for c in df.columns:
        s = df[c]
        r = {"sheet": sheet, "variable": c, "dtype": str(s.dtype), "n_rows": len(s), "n_missing": int(s.isna().sum()),
             "missing_pct": round(100 * s.isna().mean(), 4)}
        if c in num:
            r.update(min=s.min(), max=s.max(), mean=s.mean())
        if pd.api.types.is_datetime64_any_dtype(s.dtype):
            r.update(first=str(s.min()), last=str(s.max()))
        rows.append(r)
    q = pd.DataFrame(rows)
    tcol = next((c for c in df.columns if c in ("date", "time_utc", "month", "valid_time")), None)
    k = [x for x in keys if x in df] + ([tcol] if tcol else [])
    q.attrs["duplicates"] = int(df.duplicated(subset=k).sum()) if k else 0
    return q


def normalise(df: pd.DataFrame) -> pd.DataFrame:
    """One dtype convention for Excel, Parquet and verification: datetimes -> datetime64[ns]; text -> pandas string
    dtype with NaN as the missing marker (None/NaN become a real missing value, never the text 'None')."""
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c].dtype):
            df[c] = df[c].astype("datetime64[ns]")
        elif pd.api.types.is_object_dtype(df[c].dtype) or pd.api.types.is_string_dtype(df[c].dtype):
            if df[c].map(lambda v: v is None or isinstance(v, str) or (isinstance(v, float) and np.isnan(v))).all():
                df[c] = df[c].astype(pd.StringDtype(na_value=np.nan))
    return df


def write_book(name: str, sheets: dict, meta: dict, dictionary: pd.DataFrame, sources: pd.DataFrame, extra_quality=None):
    """sheets: {sheet_name: DataFrame} (Dataset sheets). Writes xlsx + parquet; returns verification records."""
    path = XL / f"{name}.xlsx"
    sheets = {sn: normalise(df) for sn, df in sheets.items()}
    qual = []
    for sn, df in sheets.items():
        assert len(df) <= EXCEL_MAX_ROWS, f"{name}/{sn} exceeds Excel row limit"
        q = quality(df, sn)
        qual.append(q.assign(duplicate_keys=q.attrs["duplicates"]))
    qual = pd.concat(qual, ignore_index=True)
    if extra_quality is not None:
        qual = pd.concat([qual, extra_quality], ignore_index=True)
    md = pd.DataFrame([{"field": k, "value": json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}
                       for k, v in {**meta, "workbook": f"{name}.xlsx", "generated_utc": NOW,
                                    "generator": "experiments/e01b_excel_datasets.py",
                                    "missing_value_semantics": "empty cell = missing (NaN); no imputation in this workbook",
                                    "dataset_sheets": list(sheets)}.items()])
    tmp = path.with_name(f".{path.stem}.{os.getpid()}.tmp.xlsx")
    with pd.ExcelWriter(tmp, engine="openpyxl") as xw:
        for sn, df in sheets.items():
            df.to_excel(xw, sheet_name=sn, index=False)
        md.to_excel(xw, sheet_name="Metadata", index=False)
        dictionary.to_excel(xw, sheet_name="Data_Dictionary", index=False)
        sources.to_excel(xw, sheet_name="Source_Information", index=False)
        qual.to_excel(xw, sheet_name="Data_Quality_Summary", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            for col in ws.iter_cols(min_row=1, max_row=1):
                ws.column_dimensions[col[0].column_letter].width = min(max(12, len(str(col[0].value)) + 2), 60)
    for attempt in range(6):                       # atomic replace; retry transient Windows file locks
        try:
            os.replace(tmp, path); break
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(5)
    recs = []
    for sn, df in sheets.items():
        pq = PQ / f"{name}__{sn}.parquet"
        df.to_parquet(pq, index=False)
        recs.append(verify(path, sn, df, pq))
    print(f"{name}.xlsx: {', '.join(f'{s} {len(d):,} rows' for s, d in sheets.items())}", flush=True)
    return recs


def verify(path, sheet, df, pq):
    back = pd.read_excel(path, sheet_name=sheet)
    pqd = pd.read_parquet(pq)
    res = {"workbook": path.name, "sheet": sheet, "rows": len(df), "cols": df.shape[1], "parquet": pq.name,
           "parquet_sha256": hashlib.sha256(pq.read_bytes()).hexdigest()}
    try:
        pd.testing.assert_frame_equal(pqd, df, check_exact=True)
        a = back.copy(); b = df.copy()
        for c in b.columns:                        # Excel has no tz/int-with-NaN types; compare semantically exact
            if pd.api.types.is_object_dtype(b[c].dtype) or pd.api.types.is_string_dtype(b[c].dtype) or pd.api.types.is_bool_dtype(b[c].dtype):
                a[c] = a[c].astype(object).where(a[c].notna(), None).astype(str)
                b[c] = b[c].astype(object).where(b[c].notna(), None).astype(str)
            elif pd.api.types.is_datetime64_any_dtype(b[c].dtype):
                a[c] = pd.to_datetime(a[c]).astype("datetime64[ns]"); b[c] = pd.to_datetime(b[c]).astype("datetime64[ns]")
            else:
                a[c] = a[c].astype(float); b[c] = b[c].astype(float)
        pd.testing.assert_frame_equal(a, b, check_exact=True, check_dtype=False, check_column_type=False)
        res["excel_roundtrip"] = res["parquet_roundtrip"] = "exact"
    except AssertionError as e:
        res["excel_roundtrip"] = f"MISMATCH: {str(e)[:300]}"
    return res


def ddict(rows):
    return pd.DataFrame(rows, columns=["variable", "description", "unit", "category", "source_variable", "notes"])


ID_DICT = [
    ("location_id", "Upazila location ID (U01-U11, alphabetical)", "-", "Identifier", "", "geoBoundaries ADM3 (BBS/OCHA)"),
    ("study_site_id", "Registered simulation site (S1-S4) or blank", "-", "Identifier", "", "research/PROTOCOL.md §5"),
    ("upazila", "Upazila name", "-", "Identifier", "", ""),
    ("centroid_lat", "Upazila centroid latitude (WGS84)", "deg N", "Derived variable", "", "geoBoundaries polygon centroid"),
    ("centroid_lon", "Upazila centroid longitude (WGS84)", "deg E", "Derived variable", "", "geoBoundaries polygon centroid"),
    ("centroid_elev_m", "Elevation at centroid", "m a.s.l.", "Satellite-derived", "", "Copernicus DEM via Open-Meteo"),
]
verif = []

# ======================================================================= NASA POWER
P_UNITS = {}
daily, hourly = [], {}
for s in SITES:
    d = json.loads((RAW / "nasa_power" / f"daily_{slug(s)}.json").read_text())
    P_UNITS.update({k: (v["units"], v["longname"]) for k, v in d["parameters"].items()})
    df = pd.DataFrame(d["properties"]["parameter"])
    n_fill = int((df == -999.0).sum().sum())
    df = df.replace(-999.0, np.nan)
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    lon, lat, el = d["geometry"]["coordinates"]
    df = df.reset_index(names="date").assign(**loc_cols(s), power_lat=lat, power_lon=lon, n_fill_replaced_site=n_fill)
    daily.append(df)
    fr = []
    for f in sorted((RAW / "nasa_power" / "hourly").glob(f"hourly_{slug(s)}_*.json")):
        h = json.loads(f.read_text())
        P_UNITS.update({f"hourly:{k}": (v["units"], v["longname"]) for k, v in h["parameters"].items()})
        fr.append(pd.DataFrame(h["properties"]["parameter"]))
    h = pd.concat(fr); h = h[~h.index.duplicated()].sort_index().replace(-999.0, np.nan)
    h.index = pd.to_datetime(h.index, format="%Y%m%d%H")
    hourly[s] = h.reset_index(names="time_utc").assign(**loc_cols(s))
pdaily = pd.concat(daily, ignore_index=True)
pcols = ["location_id", "study_site_id", "upazila", "centroid_lat", "centroid_lon", "centroid_elev_m", "power_lat",
         "power_lon", "date"] + list(d["parameters"])
pdaily = pdaily[pcols]
SOLAR = {"ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN", "ALLSKY_KT", "CLOUD_AMT"}
dd = ID_DICT + [("power_lat", "POWER grid-point latitude returned by the API", "deg N", "Identifier", "", ""),
                ("power_lon", "POWER grid-point longitude returned by the API", "deg E", "Identifier", "", ""),
                ("date", "Day (local solar time, POWER time_standard = LST)", "date", "Identifier", "", ""),
                ("time_utc", "Hour start, UTC (hourly sheets)", "datetime", "Identifier", "", "")]
for k, (u, ln) in P_UNITS.items():
    kk = k.split(":")[-1]
    cat = "Satellite-derived" if kk in SOLAR else "Reanalysis"
    dd.append((kk + (" (hourly)" if k.startswith("hourly:") else ""), ln, u, cat, kk,
               "SRB/CERES SYN1deg/FLASHFlux (1.0°)" if cat == "Satellite-derived" else "MERRA-2 / GEOS FP-IT (0.5°x0.625°)"))
src = pd.DataFrame([{"source": "NASA POWER Daily API (AG community) and Hourly API (RE community)",
                     "provider": "NASA Langley Research Center POWER Project", "api_version": d["header"]["api"]["version"],
                     "url": first_log("nasa_power").get("url", ""), "retrieved_utc": first_log("nasa_power").get("retrieved_utc", ""),
                     "native_resolution": "solar 1.0°x1.0°; meteorology 0.5°x0.625°",
                     "documentation": "datasets/raw/documents/power_docs_methodology.htm",
                     "raw_files": len(raw_files("nasa_power")), "raw_sha256_manifest": "datasets/metadata/raw_sha256.json",
                     "spatial_dependency": "Solar parameters identical at all four sites (one 1° cell); meteorology shared by Porsha, Niamatpur, Naogaon Sadar (DATASET_REGISTRY)",
                     "latency": "within several days of real time (POWER methodology page)"}])
verif += write_book("NASA_POWER_2015_2025",
                    {"Daily_Dataset": pdaily, **{f"Hourly_{STUDY[s]}_{slug(s)}"[:31]: hourly[s] for s in SITES}},
                    {"title": "NASA POWER daily and hourly data, Naogaon study sites", "period": "2015-01-01 to 2025-12-31",
                     "category": "Satellite-derived (solar) and Reanalysis (meteorology)", "locations": "4 study sites (S1-S4)",
                     "fill_value_in_source": -999.0, "fill_values_replaced_daily": int(pdaily.isna().sum().sum())},
                    ddict(dd), src)

# ======================================================================= CHIRPS v3
months, arr, tr = chirps_monthly_stack()
a, b, c, d_, e, f = tr
rows, cols = np.indices(arr.shape[1:])
grid = pd.DataFrame({"month": np.repeat(months, arr.shape[1] * arr.shape[2]),
                     "pixel_row": np.tile(rows.ravel(), len(months)), "pixel_col": np.tile(cols.ravel(), len(months)),
                     "pixel_center_lat": np.tile((f + e * (rows.ravel() + 0.5)).round(4), len(months)),
                     "pixel_center_lon": np.tile((c + a * (cols.ravel() + 0.5)).round(4), len(months)),
                     "precip_mm": arr.reshape(len(months), -1).ravel()})
n_nodata = int((grid.precip_mm < 0).sum())
grid["precip_mm"] = grid.precip_mm.where(grid.precip_mm >= 0)
up = []
for u in UPAZILAS:
    lat, lon = CENT[u]
    col, row = int((lon - c) / a), int((lat - f) / e)
    s_ = pd.Series(arr[:, row, col], index=months)
    up.append(pd.DataFrame({**loc_cols(u), "pixel_row": row, "pixel_col": col, "month": months,
                            "precip_mm": s_.where(s_ >= 0).to_numpy()}))
up = pd.concat(up, ignore_index=True)
dd = ID_DICT + [("month", "Calendar month (first day)", "date", "Identifier", "", ""),
                ("pixel_row", "Row in the 17x19 Naogaon window", "-", "Identifier", "", ""),
                ("pixel_col", "Column in the 17x19 Naogaon window", "-", "Identifier", "", ""),
                ("pixel_center_lat", "Pixel centre latitude", "deg N", "Identifier", "", "affine transform of the COG window"),
                ("pixel_center_lon", "Pixel centre longitude", "deg E", "Identifier", "", ""),
                ("precip_mm", "Monthly precipitation total", "mm month-1", "Satellite-derived",
                 "CHIRPS v3.0 monthly", "Satellite IR (+ IMERG) blended with station data; nodata -> empty")]
src = pd.DataFrame([{"source": "CHIRPS v3.0 monthly global COG, window subset", "provider": "UCSB Climate Hazards Center",
                     "url_example": first_log("chirps_v3").get("url", ""), "retrieved_utc": first_log("chirps_v3").get("retrieved_utc", ""),
                     "native_resolution": "0.05°", "window_bounds": "lon 88.30-89.25, lat 24.45-25.30",
                     "documentation": "datasets/raw/documents/chirps_v3_readme.txt",
                     "raw_files": len(raw_files("chirps_v3")), "latency": "preliminary ~2 days, final ~3 weeks (Funk et al. 2015)",
                     "use_in_study": "Monthly totals rescale ERA5 daily timing -> reference rainfall rain_ref; never a forecast predictor"}])
verif += write_book("CHIRPS_2015_2025", {"Upazila_Pixel_Monthly": up, "Grid_Monthly": grid},
                    {"title": "CHIRPS v3 monthly rainfall over Naogaon", "period": "2015-01 to 2025-12 (132 months)",
                     "category": "Satellite-derived (station-blended)", "grid": "17 rows x 19 cols, 0.05°",
                     "nodata_cells": n_nodata, "months_present": len(months)},
                    ddict(dd), src)

# ======================================================================= ERA5 and ERA5-Land (Open-Meteo archive)
def openmeteo(folder, kind, u):
    j = json.loads((RAW / folder / f"{kind}_{slug(u)}.json").read_text())
    blk = j[kind]
    df = pd.DataFrame(blk); df.insert(0, "date" if kind == "daily" else "time_local", pd.to_datetime(df.pop("time")))
    return df.assign(**loc_cols(u), grid_lat=j["latitude"], grid_lon=j["longitude"], grid_elev_m=j.get("elevation")), \
        j[f"{kind}_units"], j


for folder, title, res in (("era5", "ERA5", "0.25°"), ("era5_land", "ERA5-Land", "0.1°")):
    dfs, units, js = [], {}, None
    for u in UPAZILAS:
        df, units, js = openmeteo(folder, "daily", u); dfs.append(df)
    dly = pd.concat(dfs, ignore_index=True)
    vars_ = [k for k in units if k != "time"]
    lead = list(loc_cols(UPAZILAS[0])) + ["grid_lat", "grid_lon", "grid_elev_m", "date"]
    dly = dly[lead + vars_]
    sheets = {"Daily_Dataset": dly}
    null_vars = [v for v in vars_ if dly[v].isna().all()]
    dd = ID_DICT + [("grid_lat", "Native grid-cell latitude returned by Open-Meteo", "deg N", "Identifier", "", ""),
                    ("grid_lon", "Native grid-cell longitude", "deg E", "Identifier", "", ""),
                    ("grid_elev_m", "Grid-cell elevation (Open-Meteo)", "m", "Identifier", "", ""),
                    ("date", "Day (timezone as requested from Open-Meteo, see Metadata)", "date", "Identifier", "", "")]
    for v in vars_:
        note = "ALL VALUES NULL in Open-Meteo's ERA5-Land archive (D-2A-002); not used" if v in null_vars else ""
        if v == "et0_fao_evapotranspiration":
            note = "Open-Meteo-computed FAO-56 ET0 (reference only; study ET0 is recomputed, see Master_Dataset)"
        dd.append((v, v.replace("_", " "), units[v], "Reanalysis", v, note))
    if folder == "era5_land":
        for u in UPAZILAS:
            h, hu, _ = openmeteo(folder, "hourly", u)
            sheets[f"Hourly_SM_{LOC[u]}_{slug(u)}"[:31]] = h
        for v, un in hu.items():
            if v != "time":
                dd.append((v + " (hourly)", "Volumetric soil water content", un, "Reanalysis", v, "ERA5-Land land-surface model estimate, not an observation"))
        dd.append(("time_local", "Hour (Open-Meteo timezone, see Metadata)", "datetime", "Identifier", "", ""))
    src = pd.DataFrame([{"source": f"{title} via Open-Meteo Historical Weather API (archive)", "provider": "ECMWF / Copernicus C3S; served by Open-Meteo",
                         "url": first_log(folder).get("url", ""), "retrieved_utc": first_log(folder).get("retrieved_utc", ""),
                         "native_resolution": res, "timezone_in_response": js.get("timezone"),
                         "raw_files": len(raw_files(folder)),
                         "latency": "ERA5 ~5 days; ERA5-Land 2-3 months (Munoz-Sabater et al. 2021)",
                         "spatial_dependency": "upazilas sharing a grid cell have identical series (see grid_lat/grid_lon)"}])
    verif += write_book(f"{title.replace('-', '_').upper()}_2015_2025", sheets,
                        {"title": f"{title} daily{' and hourly soil moisture' if folder == 'era5_land' else ''}, 11 Naogaon upazilas",
                         "period": "2015-01-01 to 2025-12-31", "category": "Reanalysis", "null_variables": null_vars,
                         "distinct_grid_cells": int(dly[["grid_lat", "grid_lon"]].drop_duplicates().shape[0])},
                        ddict(dd), src)

# ======================================================================= SoilGrids
rawsoil = json.loads((RAW / "soilgrids" / "sites_point_values.json").read_text())
rs = []
for key, vals in rawsoil.items():
    prop, depth = key.split("_")[0], key.split("_")[1]
    for s, v in vals.items():
        rs.append({**loc_cols(s), "property": prop, "depth": depth, "value_mapped_units": v,
                   "conversion_factor": SOIL_FACTORS[prop], "value": v / SOIL_FACTORS[prop], "unit": SOIL_UNITS[prop]})
rs = pd.DataFrame(rs)
st = soil_table().reset_index(names="upazila")
st = pd.DataFrame([{**loc_cols(r.upazila), **{k: getattr(r, k) for k in st.columns if k != "upazila"}} for r in st.itertuples()])
dd = ID_DICT + [("property", "SoilGrids property code", "-", "Identifier", "", ""), ("depth", "Depth interval", "cm", "Identifier", "", ""),
                ("value_mapped_units", "Value as stored in SoilGrids (integer mapped units)", "see unit/factor", "Estimated parameter", "", "SoilGrids 2.0 is a machine-learning prediction, not a measurement"),
                ("conversion_factor", "Divide mapped value by this factor", "-", "Identifier", "", "ISRIC conversion table"),
                ("value", "Value in conventional units", "see unit", "Estimated parameter", "", ""),
                ("clay/sand/silt", "Texture fractions, 0-30 cm thickness-weighted", "%", "Estimated parameter", "SoilGrids", ""),
                ("bdod", "Bulk density 0-30 cm", "g cm-3", "Estimated parameter", "SoilGrids", ""),
                ("soc", "Soil organic carbon 0-30 cm", "g kg-1", "Estimated parameter", "SoilGrids", ""),
                ("om_pct", "Organic matter = SOC x 1.724 / 10", "%", "Derived variable", "", "van Bemmelen factor"),
                ("theta_wp/theta_fc/theta_sat", "Water content at 1500 kPa / 33 kPa / saturation", "m3 m-3", "Derived variable", "", "Saxton & Rawls (2006) pedotransfer; SoilGrids 'latest' has no water-retention layers (HTTP 404)"),
                ("porosity_bd", "1 - bulk density / 2.65", "m3 m-3", "Derived variable", "", "cross-check")]
src = pd.DataFrame([{"source": "SoilGrids 2.0 ('latest' VRT/COG point sampling)", "provider": "ISRIC - World Soil Information",
                     "url_example": first_log("soilgrids").get("url", ""), "retrieved_utc": first_log("soilgrids").get("retrieved_utc", ""),
                     "native_resolution": "250 m", "unavailable": "wv0033, wv1500 (HTTP 404 in 'latest')"}])
verif += write_book("SoilGrids", {"Raw_Point_Values": rs, "Site_Soil_Hydraulics": st},
                    {"title": "SoilGrids 2.0 soil properties at the four study-site centroids", "category": "Estimated parameter (+ Derived)"},
                    ddict(dd), src)

# ======================================================================= Crop calendar
wk = pd.DataFrame([{"season": k, "transplanting_week_first": v["tp"][0], "transplanting_week_last": v["tp"][1],
                    "heading_week": v["heading"], "flowering_week": v["flowering"], "harvest_week_first": v["harvest"][0],
                    "harvest_week_last": v["harvest"][1], "total_duration_bamis": v["duration"]} for k, v in C.BAMIS_WEEKS.items()])
design = json.load(open(ROOT / "models" / "system_design.json"))
cal = []
for sn in C.BAMIS_WEEKS:
    for y in range(2015, 2026):
        s, tp = C.season(sn, y)
        cal.append({"season": sn, "year": y, "transplanting_date": pd.Timestamp(tp),
                    "land_prep_start_unconstrained": pd.Timestamp(tp) - pd.Timedelta(days=C.PREP_DAYS),
                    "harvest_date": pd.Timestamp(tp) + pd.Timedelta(days=s.field_days), "field_days": s.field_days,
                    "sensitive_window_days_before_harvest": f"{s.flower_window[0]}-{s.flower_window[1]}",
                    "final_drain_days": s.final_drain_days,
                    "complete_in_data_period": (pd.Timestamp(tp) - pd.Timedelta(days=max(v['prep_days'][sn] for v in design.values()))) >= pd.Timestamp("2015-01-01")
                                                and pd.Timestamp(tp) + pd.Timedelta(days=s.field_days) <= pd.Timestamp("2025-12-31")})
cal = pd.DataFrame(cal)
prep = pd.DataFrame([{**loc_cols(site), "season": sn, "land_prep_days_simulation": v["prep_days"][sn]}
                     for site, v in design.items() for sn in v["prep_days"]])
kc = pd.DataFrame([{"stage": "initial", "kc": 1.05}, {"stage": "mid-season", "kc": 1.20}, {"stage": "end", "kc": "0.90-0.60"},
                   {"stage": "rooting depth", "kc": "0.5-1.0 m"}, {"stage": "depletion fraction p", "kc": 0.20}])
dd = ddict([("season", "Rice season", "-", "Identifier", "", "Aus, Aman, Boro"),
            ("*_week*", "Agro-meteorological standard week (week 1 = 1-7 Jan)", "week", "Estimated parameter", "BAMIS calendar", "Rajshahi region incl. Naogaon"),
            ("transplanting_date", "Middle of the BAMIS transplanting window", "date", "Derived variable", "", "config.season()"),
            ("harvest_date", "Middle of the BAMIS harvest window", "date", "Derived variable", "", ""),
            ("field_days", "Transplanting to harvest", "d", "Derived variable", "", ""),
            ("land_prep_start_unconstrained", "Transplanting - 7 d (requirement runs)", "date", "Scenario assumption", "", "PREP_DAYS = 7 [ASSUMPTION]"),
            ("land_prep_days_simulation", "Land-preparation window used in scheduling (max(7, median days needed by sized system))", "d", "Derived variable", "models/system_design.json", "D-2A-007/008"),
            ("complete_in_data_period", "Season (incl. longest prep window) lies inside 2015-01-01..2025-12-31", "bool", "Derived variable", "", "Only complete seasons are evaluated"),
            ("kc", "FAO-56 single crop coefficient for rice", "-", "Estimated parameter", "FAO-56 Table 12", "")])
src = pd.DataFrame([{"source": "BAMIS Crop Weather Calendars, Rajshahi region (Boro 5105, Aus 5072, Aman 5085)", "files": "datasets/raw/documents/bamis_rajshahi_*.pdf",
                     "note": "BRRI Rice Knowledge Bank pages contained injected spam and no variety content -> not used (D-2A-001)"},
                    {"source": "FAO Irrigation and Drainage Paper 56 (Allen et al. 1998), ch. 6 and 8", "files": "datasets/raw/documents/fao56_ch6_single_kc.htm; fao56_ch8_water_stress.htm", "note": ""}])
verif += write_book("Rice_Crop_Calendar", {"BAMIS_Standard_Weeks": wk, "Season_Dates_2015_2025": cal,
                                           "Land_Prep_Windows": prep, "FAO56_Rice_Kc": kc.astype({"kc": str})},
                    {"title": "Rice crop calendars (Aus, Aman, Boro), Naogaon", "category": "Estimated parameter + Derived"}, dd, src)

# ======================================================================= Groundwater (scenario only)
gw = pd.DataFrame([
    {"parameter": "static_water_level_base", "value": C.GW_DEPTH_M, "unit": "m below ground", "category": "Scenario assumption", "range_tested": "6, 12, 18, 25", "basis": "No public site records (BWDB login, BMDA DNS failure); regional declining trends: Shamsudduha et al. 2009, Mojid et al. 2019"},
    {"parameter": "drawdown", "value": C.DRAWDOWN_M, "unit": "m", "category": "Scenario assumption", "range_tested": None, "basis": "[ASSUMPTION] config.DRAWDOWN_M"},
    {"parameter": "friction_head_at_bep", "value": C.FRICTION_M, "unit": "m", "category": "Scenario assumption", "range_tested": None, "basis": "[ASSUMPTION] config.FRICTION_M"},
    {"parameter": "static_head_design", "value": C.GW_DEPTH_M + C.DRAWDOWN_M, "unit": "m", "category": "Derived variable", "range_tested": "9, 15, 21, 28", "basis": "static level + drawdown"},
])
avail = pd.DataFrame([{"source": "BWDB groundwater hydrographs", "status": "Unavailable", "reason": "portal requires login", "file": "datasets/raw/documents/bwdb_hydrology_home.htm"},
                      {"source": "BMDA irrigation portal", "status": "Unavailable", "reason": "irrigation.bmdabd.com did not resolve (DNS) on 2026-11-24", "file": None},
                      {"source": "NASA SMAP (Earthdata)", "status": "Unavailable", "reason": "Earthdata login required; ERA5-Land soil moisture used instead", "file": None}])
verif += write_book("Groundwater_Parameters", {"Scenario_Parameters": gw, "Data_Availability": avail},
                    {"title": "Groundwater head parameters (scenarios - no observations)", "category": "Scenario assumption",
                     "warning": "No observed groundwater series is included; values are scenarios for sensitivity analysis"},
                    ddict([("parameter", "Parameter name", "-", "Identifier", "", ""), ("value", "Base value", "see unit", "Scenario assumption", "", "")]),
                    pd.DataFrame([{"source": "src/solarintel/config.py", "note": "every value tagged [SOURCE]/[ASSUMPTION]/[SCENARIO] in code"}]))

# ======================================================================= Solar panel
m = module(); cfg = PVConfig()
mod = pd.DataFrame([{"parameter": k, "value": float(m[k]) if isinstance(m[k], (int, float, np.floating, np.integer)) else str(m[k])}
                     for k in m.index]).astype({"value": str})
pvp = pd.DataFrame([{"parameter": "module", "value": MODULE_NAME, "unit": "-", "category": "Estimated parameter", "source": "CEC module database (pvlib)"},
                    {"parameter": "module_stc_power", "value": C.MODULE_W, "unit": "W", "category": "Estimated parameter", "source": "CEC database"},
                    {"parameter": "tilt", "value": cfg.tilt, "unit": "deg", "category": "Scenario assumption", "source": "~site latitude"},
                    {"parameter": "azimuth", "value": cfg.azimuth, "unit": "deg", "category": "Scenario assumption", "source": "due south"},
                    {"parameter": "albedo", "value": cfg.albedo, "unit": "-", "category": "Scenario assumption", "source": None},
                    {"parameter": "dc_loss", "value": cfg.dc_loss, "unit": "-", "category": "Scenario assumption", "source": "soiling 3% + mismatch 2% + wiring 2%"},
                    {"parameter": "model_chain", "value": "Erbs decomposition -> Perez transposition -> Faiman cell temperature -> CEC single-diode MPP", "unit": "-", "category": "Method", "source": "src/solarintel/pv.py"}]).astype({"value": str})
sysd = pd.DataFrame([{**loc_cols(s), **{k: v for k, v in r.items() if k != "prep_days"}} for s, r in design.items()])
verif += write_book("Solar_Panel_Parameters", {"PV_System_Parameters": pvp, "CEC_Module_Parameters": mod, "Sized_Systems": sysd},
                    {"title": "Solar PV parameters and sized systems", "category": "Estimated parameter + Scenario + Derived",
                     "note": "Sized_Systems is a model output (e03, training years 2015-2021) - see results/tables/e03_sizing.csv"},
                    ddict([("parameter", "Parameter", "-", "Identifier", "", ""), ("n_modules", "Modules in the sized array", "-", "Derived variable", "e03", ""),
                           ("kwp", "Array STC capacity", "kWp", "Derived variable", "e03", ""), ("pump_kw", "Rated pump electrical input", "kW", "Derived variable", "e03", "")]),
                    pd.DataFrame([{"source": "pvlib CEC module database", "version": __import__("pvlib").__version__}]))

# ======================================================================= Pump
pmp = Pump(q_bep_m3h=78.2, h_static_m=C.GW_DEPTH_M + C.DRAWDOWN_M)
pp = pd.DataFrame([{"parameter": k, "value": getattr(pmp, k), "category": "Scenario assumption" if k in ("eta_max", "shutoff_ratio") else ("Estimated parameter" if k.startswith("eta") else "Example design")}
                   for k in ("shutoff_ratio", "eta_max", "eta_motor", "eta_vfd", "n_max", "friction_m_at_bep")])
p_, q_, h_, n_ = pmp.curve()
curve = pd.DataFrame({"p_in_w": p_, "q_m3h": q_, "head_m": h_, "speed_ratio": n_}).assign(example_q_bep_m3h=78.2, h_static_m=15.0)
sz = pd.read_csv(ROOT / "results" / "tables" / "e03_sizing.csv")
verif += write_book("Water_Pump_Parameters", {"Pump_Model_Parameters": pp, "Example_Pump_Curve_15m": curve, "Sizing_All_Heads": sz},
                    {"title": "Solar submersible pump (VFD) model parameters", "equations": "affinity laws; system curve H_static + kQ^2; eta parabola about BEP (src/solarintel/pump.py)",
                     "category": "Scenario assumption + Derived", "note": "Example curve: Q_bep 78.2 m3/h at 15 m static head (Niamatpur design); no physical pump was tested"},
                    ddict([("p_in_w", "Electrical input power", "W", "Derived variable", "", ""), ("q_m3h", "Flow", "m3 h-1", "Derived variable", "", ""),
                           ("head_m", "Total dynamic head", "m", "Derived variable", "", ""), ("speed_ratio", "VFD speed ratio n", "-", "Derived variable", "", "")]),
                    pd.DataFrame([{"source": "src/solarintel/pump.py; results/tables/e03_sizing.csv"}]))

# ======================================================================= Archived NWP
nw = []
for f in sorted((RAW / "nwp_previous_runs").glob("*.json")):
    j = json.loads(f.read_text()); h = pd.DataFrame(j["hourly"])
    model, rest = f.stem.split("_", 2)[:2], f.stem
    mdl = "ecmwf_ifs025" if f.stem.startswith("ecmwf") else "gfs_seamless"
    site = next(s for s in SITES if f.stem[len(mdl) + 1:-5] == slug(s))
    h.insert(0, "valid_time", pd.to_datetime(h.pop("time")))
    nw.append(h.assign(model=mdl, **loc_cols(site), grid_lat=j["latitude"], grid_lon=j["longitude"]))
    units = j["hourly_units"]
nw = pd.concat(nw, ignore_index=True)
lead = ["model"] + list(loc_cols(SITES[0])) + ["grid_lat", "grid_lon", "valid_time"]
nw = nw[lead + [c for c in nw.columns if c not in lead]]
dd = ID_DICT + [("model", "NWP model (Open-Meteo identifier)", "-", "Identifier", "", "ECMWF IFS 0.25°; NCEP GFS seamless"),
                ("valid_time", "Valid hour (timezone per Open-Meteo request)", "datetime", "Identifier", "", "")] + \
     [(k, k.replace("_", " ") + " (forecast issued K days before valid day)", u, "Archived forecast", k, "") for k, u in units.items() if k != "time"]
verif += write_book("Archived_Weather_Forecasts", {"Hourly_NWP": nw},
                    {"title": "Archived operational NWP forecasts (Open-Meteo Previous Runs API)", "period": "2024-2025 (test period only)",
                     "category": "Archived forecast", "note": "ECMWF archive starts 2024-02-04; lead K = run issued K days before valid day"},
                    ddict(dd), pd.DataFrame([{"source": "Open-Meteo Previous Runs API", "url": first_log("nwp_previous_runs").get("url", ""),
                                              "retrieved_utc": first_log("nwp_previous_runs").get("retrieved_utc", "")}]))

# ======================================================================= Master (frozen processed)
frz = json.load(open(ROOT / "datasets" / "metadata" / "processed_freeze_sha256.json"))
ms = []
for s in SITES:
    df = pd.read_csv(PROC / f"daily_{slug(s)}.csv", parse_dates=["date"])
    ms.append(df.assign(**loc_cols(s)))
ms = pd.concat(ms, ignore_index=True)
lead = list(loc_cols(SITES[0])) + ["date"]
ms = ms[lead + [c for c in ms.columns if c not in lead]]
CAT = {"tmax": ("Reanalysis", "°C", "ERA5-Land"), "tmin": ("Reanalysis", "°C", "ERA5-Land"), "tmean": ("Reanalysis", "°C", "ERA5-Land"),
       "rh": ("Reanalysis", "%", "ERA5-Land"), "tdew": ("Reanalysis", "°C", "ERA5-Land"), "rain_era5": ("Reanalysis", "mm d-1", "ERA5"),
       "rs_era5": ("Reanalysis", "MJ m-2 d-1", "ERA5"), "u10": ("Reanalysis", "m s-1", "ERA5"), "et0_openmeteo_era5": ("Reanalysis", "mm d-1", "ERA5 (Open-Meteo FAO-56)"),
       "rain_power": ("Reanalysis", "mm d-1", "POWER PRECTOTCORR"), "rs_power": ("Satellite-derived", "MJ m-2 d-1", "POWER ALLSKY_SFC_SW_DWN"),
       "rs_clear_power": ("Satellite-derived", "MJ m-2 d-1", "POWER"), "kt": ("Satellite-derived", "-", "POWER ALLSKY_KT"),
       "t2m_power": ("Reanalysis", "°C", "POWER"), "tmax_power": ("Reanalysis", "°C", "POWER"), "tmin_power": ("Reanalysis", "°C", "POWER"),
       "tdew_power": ("Reanalysis", "°C", "POWER"), "rh_power": ("Reanalysis", "%", "POWER"), "u2_power": ("Reanalysis", "m s-1", "POWER"),
       "ps": ("Reanalysis", "kPa", "POWER"), "qv": ("Reanalysis", "g kg-1", "POWER"), "cloud": ("Satellite-derived", "%", "POWER CLOUD_AMT"),
       "chirps_month_mm": ("Satellite-derived", "mm month-1", "CHIRPS v3 site pixel"),
       "rain_ref": ("Derived variable", "mm d-1", "ERA5 daily timing rescaled to CHIRPS monthly total"),
       "rain_ref_flag": ("Derived variable", "-", "scaled / even_split / no_chirps"), "u2": ("Derived variable", "m s-1", "FAO-56 Eq. 47 from u10"),
       "et0": ("Derived variable", "mm d-1", "FAO-56 Penman-Monteith (ERA5-Land T/Td, ERA5 wind, POWER Rs)"),
       "sm_0_to_7cm": ("Reanalysis", "m3 m-3", "ERA5-Land daily mean"), "sm_7_to_28cm": ("Reanalysis", "m3 m-3", "ERA5-Land daily mean"),
       "sm_28_to_100cm": ("Reanalysis", "m3 m-3", "ERA5-Land daily mean")}
missing_dict = [c for c in ms.columns if c not in CAT and c not in lead]
assert not missing_dict, f"undocumented master columns: {missing_dict}"
dd = ID_DICT + [("date", "Day", "date", "Identifier", "", "")] + [(k, v[2], v[1], v[0], v[2], "") for k, v in CAT.items() if k in ms]
verif += write_book("Master_Dataset_2015_2025", {"Daily_Master": ms},
                    {"title": "Harmonised daily master dataset, four study sites (frozen model input)", "period": "2015-01-01 to 2025-12-31",
                     "frozen_manifest": "datasets/metadata/processed_freeze_sha256.json", "frozen_utc": frz["frozen_utc"],
                     "processed_sha256": {k: v["sha256"] for k, v in frz["files"].items()},
                     "split": "train 2015-2021 | validation 2022-2023 | test 2024-2025 (test years also used in a superseded attempt - not unseen)"},
                    ddict(dd), pd.DataFrame([{"source": "datasets/processed/daily_<site>.csv (src/solarintel/data.py build_site)",
                                              "note": "Excel copy for reading; models read the frozen CSVs (identical values verified)"}]))

# ======================================================================= Registry
reg_md = (ROOT / "datasets" / "DATASET_REGISTRY.md").read_text(encoding="utf-8")
tbl = [line for line in reg_md.splitlines() if line.startswith("| ") and not line.startswith("| #") and not line.startswith("|:") and "---" not in line]
reg = []
for line in tbl:
    p = [x.strip() for x in line.strip("|").split("|")]
    if len(p) == 5 and p[0].isdigit():
        reg.append({"no": int(p[0]), "source": p[1], "class": p[2], "status": p[3], "purpose": p[4]})
reg = pd.DataFrame(reg)
CATMAP = {1: "Satellite-derived + Reanalysis", 2: "Satellite-derived", 3: "Reanalysis", 4: "Reanalysis", 5: "Estimated parameter",
          6: "(unavailable)", 7: "Archived forecast", 8: "Estimated parameter", 9: "(not used)", 10: "Estimated parameter",
          11: "(unavailable)", 12: "(unavailable)", 13: "(not used)", 14: "Reference statistics", 15: "Reference statistics",
          16: "Administrative boundaries", 17: "Satellite-derived", 18: "Estimated parameter"}
reg["data_category"] = reg.no.map(CATMAP)
reg["observed_in_situ"] = "no"
wb = pd.DataFrame([{"workbook": r["workbook"], "sheet": r["sheet"], "rows": r["rows"], "cols": r["cols"],
                    "parquet": r["parquet"], "parquet_sha256": r["parquet_sha256"], "excel_roundtrip": r.get("excel_roundtrip")} for r in verif])
raw = pd.DataFrame([{"file": k, "sha256": v} for k, v in RAWSHA.items()])
verif += write_book("Dataset_Registry", {"Registry": reg, "Workbooks": wb, "Raw_File_SHA256": raw},
                    {"title": "Dataset registry (Excel form of datasets/DATASET_REGISTRY.md)", "retrieval_date": "2026-11-24",
                     "observed_data_note": "No in-situ observed series was publicly obtainable; all meteorological inputs are satellite-derived, reanalysis or archived forecasts"},
                    ddict([("class", "M mandatory, S supplementary, O optional, U unavailable", "-", "Identifier", "", "")]),
                    pd.DataFrame([{"source": "datasets/DATASET_REGISTRY.md; datasets/metadata/download_log.jsonl; datasets/metadata/raw_sha256.json"}]))

# ======================================================================= verification summary
xs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(XL.glob("*.xlsx"))}
out = {"generated_utc": NOW, "sheets": verif, "workbook_sha256": xs}
json.dump(out, open(XL / "excel_verification.json", "w"), indent=1, default=str)
bad = [r for r in verif if r.get("excel_roundtrip") != "exact"]
print(f"{len(xs)} workbooks, {len(verif)} dataset sheets; exact Excel/Parquet round-trip: {len(verif) - len(bad)}/{len(verif)}")
for r in bad:
    print("MISMATCH", r["workbook"], r["sheet"], r["excel_roundtrip"])
sys.exit(1 if bad else 0)
