"""E02-E05: water requirements, PV sizing, main strategy comparison, PV-size sweep, sensitivity.
Test seasons: Aus, Aman, Boro 2015-2025 (out-of-sample forecasts from E01).
Outputs: results/tables/e02_*.csv, results/e02_traces.pkl, results/e02_manifest.json
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.config import Params, with_changes  # noqa: E402
from solarintel.harness import default_strategies, design_kwp, run_batch  # noqa: E402
from solarintel.scheduler import MPCConfig, Strategy  # noqa: E402

OUT = ROOT / "results" / "tables"
OUT.mkdir(parents=True, exist_ok=True)
YEARS = range(2015, 2026)
SEASONS = ("Aus", "Aman", "Boro")
t0 = time.time()
P = Params()

# ---- 1. Conventional design sizing (training years 2001-2014 only)
sz = []
for gw in (8.0, 15.0, 25.0):
    pp = with_changes(P, pump=dict(gw_depth_m=gw))
    for s in SEASONS:
        sz.append({"gw_depth_m": gw, **design_kwp(pp, s)})
sz = pd.DataFrame(sz)
sz.round(3).to_csv(OUT / "e02_design_sizing.csv", index=False)
KWP = float(sz[(sz.gw_depth_m == 15.0) & (sz.season == "Boro")].kwp.iloc[0])
print("design kWp (Boro, 15 m):", round(KWP, 3))

# ---- 2. Irrigation requirement with unconstrained supply (5x design array)
req, _ = run_batch(P, [Strategy("CF"), Strategy("AWD")], SEASONS, YEARS, kwp=5 * KWP, fsource="ml")
req.round(3).to_csv(OUT / "e02_requirement_unconstrained.csv", index=False)

# ---- 3. Main comparison at the conventional design size
main, traces = run_batch(P, default_strategies(), SEASONS, YEARS, kwp=KWP, fsource="ml", keep_traces=True)
main.round(4).to_csv(OUT / "e02_main.csv", index=False)
pd.to_pickle(traces, ROOT / "results" / "e02_traces.pkl")


def paired_tests(df, a="SA-MPC", b="AWD", margin=1.0):
    rows = []
    for s in SEASONS:
        x = df[(df.season == s) & (df.strategy == a)].set_index("year")
        y = df[(df.season == s) & (df.strategy == b)].set_index("year")
        dv = (x.pumped_m3 - y.pumped_m3)
        dd = (x.viol_days - y.viol_days)
        try:
            p_v = wilcoxon(dv, alternative="less", zero_method="zsplit").pvalue
        except ValueError:
            p_v = np.nan
        try:
            p_ni = wilcoxon(dd - margin, alternative="less", zero_method="zsplit").pvalue
        except ValueError:
            p_ni = np.nan
        rows.append({"season": s, "comparison": f"{a} vs {b}", "n_years": len(dv),
                     "median_pumped_a_m3": x.pumped_m3.median(), "median_pumped_b_m3": y.pumped_m3.median(),
                     "median_diff_m3": dv.median(), "median_rel_diff_pct": (dv / y.pumped_m3).median() * 100,
                     "years_a_less": int((dv < 0).sum()), "p_wilcoxon_less": p_v,
                     "median_viol_a": x.viol_days.median(), "median_viol_b": y.viol_days.median(),
                     "median_viol_diff": dd.median(), "p_noninferiority_margin1": p_ni,
                     "median_etdef_a": x.et_deficit_mm.median(), "median_etdef_b": y.et_deficit_mm.median()})
    return rows


tests = []
for b in ("AWD", "AWD-R", "CF", "FI"):
    tests += paired_tests(main, "SA-MPC", b)
tests += paired_tests(main, "ORACLE", "SA-MPC")
pd.DataFrame(tests).round(4).to_csv(OUT / "e02_tests.csv", index=False)
print(pd.DataFrame(tests)[["season", "comparison", "median_rel_diff_pct", "p_wilcoxon_less", "median_viol_a",
                           "median_viol_b", "p_noninferiority_margin1"]].round(3).to_string())

# ---- 4. PV-size sweep
sweep = []
for mult in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.4, 1.6, 2.0):
    d, _ = run_batch(P, [Strategy("CF"), Strategy("AWD"), Strategy("AWD-R"), Strategy("SA-MPC")], SEASONS, YEARS,
                     kwp=KWP * mult, fsource="ml", extra={"mult": mult})
    sweep.append(d)
sweep = pd.concat(sweep)
sweep.round(4).to_csv(OUT / "e02_pv_sweep.csv", index=False)

# ---- 5. Sensitivity (array re-sized by the conventional method for each parameter set)
sens_sets = {
    "base": {},
    "gw=8m": dict(pump=dict(gw_depth_m=8.0)), "gw=25m": dict(pump=dict(gw_depth_m=25.0)),
    "SP=1.5": dict(paddy=dict(sp_ponded=1.5)), "SP=5": dict(paddy=dict(sp_ponded=5.0)),
    "eta_ww=0.35": dict(pump=dict(eta_ww=0.35)), "eta_ww=0.55": dict(pump=dict(eta_ww=0.55)),
    "eta_conv=0.70": dict(farm=dict(eta_conv=0.70)), "eta_conv=0.95": dict(farm=dict(eta_conv=0.95)),
}
sens = []
for name, ch in sens_sets.items():
    pp = with_changes(P, **ch) if ch else P
    k = design_kwp(pp)["kwp"]
    d, _ = run_batch(pp, [Strategy("AWD"), Strategy("SA-MPC")], SEASONS, YEARS, kwp=k, fsource="ml",
                     extra={"set": name, "design_kwp": k})
    sens.append(d)
sens = pd.concat(sens)
sens.round(4).to_csv(OUT / "e02_sensitivity.csv", index=False)

# ---- 6. Forecast source and rainfall weight (proposed scheduler only)
fs = []
for src in ("clim", "ml", "xgb", "perfect"):
    d, _ = run_batch(P, [Strategy("SA-MPC")], SEASONS, YEARS, kwp=KWP, fsource=src, extra={"lam": 0.5})
    fs.append(d)
for lam in (0.0, 1.0):
    d, _ = run_batch(P, [Strategy("SA-MPC", mpc=MPCConfig(lam=lam))], SEASONS, YEARS, kwp=KWP, fsource="ml",
                     extra={"lam": lam})
    fs.append(d)
for name, cfg in {"no_buffer": MPCConfig(buffer=False), "no_opportunistic": MPCConfig(opportunistic=False),
                  "no_buffer_no_opp": MPCConfig(buffer=False, opportunistic=False)}.items():
    d, _ = run_batch(P, [Strategy("SA-MPC", mpc=cfg)], SEASONS, YEARS, kwp=KWP, fsource="ml",
                     extra={"lam": 0.5, "ablation": name})
    fs.append(d)
fs = pd.concat(fs)
fs.round(4).to_csv(OUT / "e02_forecast_ablation.csv", index=False)

# ---- 7. Withdrawal-cap scenario (illustrative only: 80% of median AWD Boro pumping)
cap = 0.8 * main[(main.season == "Boro") & (main.strategy == "AWD")].pumped_m3.median()
pc = with_changes(P, farm=dict(seasonal_cap_m3=cap))
d, _ = run_batch(pc, [Strategy("AWD"), Strategy("SA-MPC")], ("Boro",), YEARS, kwp=KWP, fsource="ml",
                 extra={"cap_m3": cap})
d.round(4).to_csv(OUT / "e02_cap_scenario.csv", index=False)

rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
json.dump({"experiment": "e02_scheduling", "git": rev, "years": list(YEARS), "design_kwp": KWP,
           "forecast_file": "results/e01_forecasts.pkl", "runtime_s": round(time.time() - t0, 1)},
          open(ROOT / "results" / "e02_manifest.json", "w"), indent=1)
print("runtime", round(time.time() - t0), "s")
