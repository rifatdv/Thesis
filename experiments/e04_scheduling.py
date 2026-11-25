"""Stages 7-8: scheduler tuning (validation 2022-2023), frozen test (2024-2025), secondary all-years evaluation
(2015-2025, out-of-sample forecasts everywhere), NWP-driven arm, sensitivity, ablation and groundwater-cap runs.
Outputs: results/scheduling/*.csv|pkl, models/scheduler_config.json"""
import json
import re
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel import config as C  # noqa: E402
from solarintel.acquire import SITES, slug  # noqa: E402
from solarintel.forecast import doy_clim  # noqa: E402
from solarintel.harness import TRAIN_YEARS, System, run_case, site_daily  # noqa: E402
from solarintel.scenarios import AnalogPool  # noqa: E402

OUT = ROOT / "results" / "scheduling"; OUT.mkdir(parents=True, exist_ok=True)
SEASONS = ["Aus", "Aman", "Boro"]
t0 = time.time()
sysd = json.load(open(ROOT / "models" / "system_design.json"))
FC = pickle.load(open(ROOT / "results" / "forecast" / "scheduler_forecasts_operational.pkl", "rb"))
for k in FC:
    FC[k]["doy"] = pd.to_datetime(FC[k]["target_date"]).dt.dayofyear
ALL_FC = pd.concat([FC["oof"], FC["val"], FC["test"]]).drop_duplicates(["site", "issue", "lead"], keep="last")

# ---------------- provenance + resumable sections (DECISION_LOG D-6B-004/008)
import hashlib  # noqa: E402
import os  # noqa: E402


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


PROV = {"processed_freeze": _sha(ROOT / "datasets" / "metadata" / "processed_freeze_sha256.json"),
        "scheduler_forecasts": _sha(ROOT / "results" / "forecast" / "scheduler_forecasts_operational.pkl"),
        "system_design": _sha(ROOT / "models" / "system_design.json"),
        "code": {f: _sha(ROOT / "src" / "solarintel" / f) for f in
                 ("sim.py", "mpc.py", "harness.py", "pump.py", "sizing.py", "scenarios.py", "paddy.py", "config.py", "pv.py", "data.py")}}
_pf = OUT / "provenance.json"
if _pf.exists() and json.load(open(_pf)) != PROV:
    raise SystemExit("results/scheduling was produced from different inputs/code (provenance mismatch) - move it "
                     "aside before re-running; refusing to mix outputs (D-6B-008)")
if not _pf.exists():
    json.dump(PROV, open(_pf, "w"), indent=1)
# Parallel parts (D-6B-010): all | allyears | ablation | sens:<i>/<n>. Validation/test/NWP must already be complete for
# the partial parts; each part writes only its own section files (single writer per file, atomic).
PART = os.environ.get("SI_E04_PART", "all")


def save_csv(df, path):
    tmp = Path(str(path) + f".{os.getpid()}.tmp"); df.to_csv(tmp, index=False); os.replace(tmp, path)


def done(*names):
    return all((OUT / n).exists() for n in names)


def pool_excluding(year: int | None, src=("oof",)):
    p = pd.concat([FC[s] for s in src]).dropna(subset=["rain_obs", "rs_obs"])
    if year is not None:
        p = p[pd.to_datetime(p.target_date).dt.year != year]
    return AnalogPool(p)


def system_for(site, **kw):
    s = sysd[site]
    return System(n_modules=kw.get("n_modules", s["n_modules"]), head_static_m=kw.get("head_static_m", s["head_static_m"]),
                  eta_max=kw.get("eta_max", C.ETA_PUMP_MAX), start_scale=kw.get("start_scale", 1.0))


KNOWN = {"FIXED", "AWD", "RAIN-AWARE", "ORACLE"}


def run_set(years, strategies, fc_table, pool_fn, tag, sys_kw=None, **kw):
    bad = [n for n in strategies if not (n.startswith("SS-MPC") or n.split("#")[0] in KNOWN)]
    assert not bad, f"unknown strategy names {bad}: baseline rules dispatch on exact names (D-6B-012)"
    rows = []
    traces = {}
    for site in SITES:
        sysm = system_for(site, **(sys_kw or {}))
        for sn in SEASONS:
            for y in years:
                r, tr = run_case(site, sn, y, sysm, strategies, fc_table, pool_fn(y), **kw)
                for x in r:
                    x["set"] = tag
                rows += r
                traces[(site, sn, y)] = tr
    return pd.DataFrame(rows), traces


BASE = {"FIXED": {}, "AWD": {}, "RAIN-AWARE": {}}
# ---------------- 1. validation tuning
grid = []
for margin in (5.0, 15.0):
    for w_u in (10.0, 40.0):
        for risk in (0.3, 0.7):
            grid.append({"margin": margin, "w_u": w_u, "risk_full": risk})
val_strats = dict(BASE)
for i, g in enumerate(grid):
    val_strats[f"SS-MPC#{i}"] = g
if done("validation_runs.csv"):
    val = pd.read_csv(OUT / "validation_runs.csv"); print("validation: loaded")
else:
    val, _ = run_set([2022, 2023], val_strats, FC["val"], lambda y: pool_excluding(None, ("oof",)), "validation")
    save_csv(val, OUT / "validation_runs.csv")
vs = val.groupby("strategy")[["pumped_m3", "unmet_demand_mm", "viol_days", "stress_days"]].mean()
awd = vs.loc["AWD"]
ok = vs[vs.index.str.startswith("SS-MPC") & (vs.unmet_demand_mm <= awd.unmet_demand_mm + 1.0) & (vs.viol_days <= awd.viol_days)]
choice = (ok if len(ok) else vs[vs.index.str.startswith("SS-MPC")]).pumped_m3.idxmin()
cfg = grid[int(choice.split("#")[1])]
json.dump({"chosen": cfg, "rule": "min mean pumped s.t. unmet <= AWD+1 mm and violation days <= AWD (validation 2022-2023)",
           "feasible_found": bool(len(ok)), "validation_means": vs.round(3).reset_index().to_dict("records")},
          open(ROOT / "models" / "scheduler_config.json", "w"), indent=1)
print("chosen", cfg, "feasible", len(ok), round(time.time() - t0), "s"); print(vs.round(2).to_string())

STRATS = dict(BASE, **{"SS-MPC": cfg, "ORACLE": cfg})
# ---------------- 2. frozen test 2024-2025 (forecasts: model refit on 2015-2023; pool: OOF + validation)
if done("test_runs.csv", "test_traces.pkl"):
    test = pd.read_csv(OUT / "test_runs.csv"); print("test: loaded")
else:
    test, test_traces = run_set([2024, 2025], STRATS, FC["test"], lambda y: pool_excluding(None, ("oof", "val")), "test")
    tmp = OUT / f"test_traces.pkl.{os.getpid()}.tmp"; pickle.dump(test_traces, open(tmp, "wb")); os.replace(tmp, OUT / "test_traces.pkl")
    save_csv(test, OUT / "test_runs.csv")
print("test done", round(time.time() - t0), "s")


# ---------------- 3. NWP-driven SS-MPC on the test period (ECMWF IFS archive; climatology where unavailable)
def nwp_table():
    nwp = pd.read_pickle(ROOT / "results" / "forecast" / "test_nwp.pkl")
    e = nwp[nwp.model == "ecmwf_ifs025"]
    a = e[e.target == "amt"].rename(columns={"pred": "amt_pred"})[["site", "target_date", "lead", "amt_pred"]]
    r = e[e.target == "rs"].rename(columns={"pred": "rs_pred"})[["site", "target_date", "lead", "rs_pred"]]
    t = a.merge(r, on=["site", "target_date", "lead"], how="outer")
    t["p_wet"] = (t.amt_pred >= 1).astype(float)
    t["issue"] = pd.to_datetime(t.target_date) - pd.to_timedelta(t["lead"], unit="D")
    return t.dropna()


if not done("test_nwp_runs.csv"):
    nwpt = nwp_table()
    # plain strategy names: the baseline rules dispatch on exact names (D-6B-012); the " (NWP)" label is added after
    nwp_run, _ = run_set([2024, 2025], {"SS-MPC": cfg, "RAIN-AWARE": {}}, nwpt,
                         lambda y: pool_excluding(None, ("oof", "val")), "test_nwp")
    nwp_run["strategy"] = nwp_run["strategy"].str.replace(" (NWP)", "", regex=False) + " (NWP)"
    save_csv(nwp_run, OUT / "test_nwp_runs.csv")

# ---------------- 4. secondary all-years evaluation 2015-2025 (out-of-sample forecasts; pool excludes the year)
if not done("allyears_runs.csv") and PART in ("all", "allyears"):
    allyrs, _ = run_set(list(range(2015, 2026)), STRATS, ALL_FC, lambda y: pool_excluding(y, ("oof", "val")), "all_years")
    save_csv(allyrs, OUT / "allyears_runs.csv")
print("all-years done", round(time.time() - t0), "s")

# ---------------- 5. sensitivity (AWD vs SS-MPC, all years)
def clim_table():
    rows = []
    for s in SITES:
        d = site_daily(s); m = d.index.year.isin(TRAIN_YEARS)
        rc, pc, rsc = doy_clim(d.rain_ref, m), doy_clim((d.rain_ref >= 1).astype(float), m), doy_clim(d.rs_power, m)
        for k in range(1, 8):
            td = d.index + pd.Timedelta(days=k); doy = td.day_of_year - 1
            rows.append(pd.DataFrame({"site": s, "issue": d.index, "lead": k, "amt_pred": rc[doy], "p_wet": pc[doy], "rs_pred": rsc[doy]}))
    return pd.concat(rows)


PAIR = {"AWD": {}, "SS-MPC": cfg}
sens_specs = {
    "gw=6m (fixed array)": dict(sys_kw={"head_static_m": 6 + C.DRAWDOWN_M}),
    "gw=18m (fixed array)": dict(sys_kw={"head_static_m": 18 + C.DRAWDOWN_M}),
    "gw=25m (fixed array)": dict(sys_kw={"head_static_m": 25 + C.DRAWDOWN_M}),
    "pump eta=0.55": dict(sys_kw={"eta_max": 0.55}), "pump eta=0.80": dict(sys_kw={"eta_max": 0.80}),
    "pump start x0.5": dict(sys_kw={"start_scale": 0.5}), "pump start x1.5": dict(sys_kw={"start_scale": 1.5}),  # D-6B-007
    "PV x0.6": dict(pv=0.6), "PV x0.8": dict(pv=0.8), "PV x1.2": dict(pv=1.2),
    "S+P=1.5": dict(soil_kw={"sp_mm_d": 1.5}), "S+P=5": dict(soil_kw={"sp_mm_d": 5.0}),
    "soil Zr=0.3 m": dict(soil_kw={"zr_mm": 300.0}), "soil Zr=0.8 m": dict(soil_kw={"zr_mm": 800.0}),
    "eta_app=0.65": dict(eta_app=0.65), "eta_app=0.95": dict(eta_app=0.95),
    "forecast=climatology": dict(fc="clim"), "rain forecast x0.5": dict(fc_scale_rain=0.5),
    "rain forecast x1.5": dict(fc_scale_rain=1.5),
}
sens = []
CLIM = clim_table()
(OUT / "sens").mkdir(exist_ok=True)
if PART.startswith("sens:"):
    _i, _n = map(int, PART[5:].split("/"))
    sens_specs = {k: v for j, (k, v) in enumerate(sens_specs.items()) if j % _n == _i}
elif PART != "all":
    sens_specs = {}
for name, spec in sens_specs.items():
    sf = OUT / "sens" / (re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") + ".csv")
    if sf.exists():
        sens.append(pd.read_csv(sf)); print("sens", name, "loaded"); continue
    spec = dict(spec)
    sys_kw = spec.pop("sys_kw", {})
    if "pv" in spec:
        mult = spec.pop("pv")
        sys_kw = {}
        rows = []
        for site in SITES:
            n = max(1, int(round(sysd[site]["n_modules"] * mult)))
            for sn in SEASONS:
                for y in range(2015, 2026):
                    r, _ = run_case(site, sn, y, system_for(site, n_modules=n), PAIR, ALL_FC, pool_excluding(y, ("oof", "val")))
                    rows += r
        df = pd.DataFrame(rows)
    else:
        fct = CLIM if spec.pop("fc", None) == "clim" else ALL_FC
        df, _ = run_set(list(range(2015, 2026)), PAIR, fct, lambda y: pool_excluding(y, ("oof", "val")), "sens",
                        sys_kw=sys_kw, **spec)
    df["scenario"] = name
    save_csv(df, sf)
    sens.append(df)
    print("sens", name, round(time.time() - t0), "s")
if PART == "all":
    save_csv(pd.concat(sens), OUT / "sensitivity_runs.csv")

# ---------------- 6. ablation of SS-MPC components (all years)
abl = {"SS-MPC": cfg, "SS-MPC#S=1": dict(cfg, S1=True), "SS-MPC#no-risk-rule": dict(cfg, use_full_capacity_when_risky=False),
       "SS-MPC#H=3": dict(cfg, H=3)}
if not done("ablation_runs.csv") and PART in ("all", "ablation"):
    ab, _ = run_set(list(range(2015, 2026)), abl, ALL_FC, lambda y: pool_excluding(y, ("oof", "val")), "ablation", n_scen=20)
    save_csv(ab, OUT / "ablation_runs.csv")

# ---------------- 7. groundwater withdrawal cap (test): 80 % of the median AWD seasonal pumping per site-season
if PART != "all":
    print("part", PART, "done", round(time.time() - t0), "s"); sys.exit(0)
caps = test[test.strategy == "AWD"].groupby(["site", "season"]).pumped_m3.median() * 0.8
rows = []
for site in SITES:
    for sn in SEASONS:
        for y in (2024, 2025):
            r, _ = run_case(site, sn, y, system_for(site), PAIR, FC["test"], pool_excluding(None, ("oof", "val")),
                            budget_m3=float(caps[(site, sn)]))
            for x in r:
                x["budget_m3"] = float(caps[(site, sn)])
            rows += r
save_csv(pd.DataFrame(rows), OUT / "cap_runs.csv")
print("all done", round(time.time() - t0), "s")
