"""Stage 5: forecasting experiments.
 (1) validation grid search (2022-2023) and frozen test evaluation (2024-2025, refit on 2015-2023) for two
     data-availability settings: idealised (all predictors, latency 0) and operational (POWER only, 3-day lag);
 (2) archived NWP (ECMWF IFS, GFS) on the test period;
 (3) forecast sets for the scheduler: validation predictions (train 2015-2021), test predictions
     (train 2015-2023) and an out-of-fold analog pool (leave-one-year-out over 2015-2021).
Outputs: results/forecast/*.pkl, results/tables/e02_*.csv, models/forecast_selection.json
"""
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, r2_score, recall_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.acquire import SITES, slug  # noqa: E402
from solarintel.forecast import LEADS, MODEL_GRID, SEED, WET, predict_period, run  # noqa: E402

OUT = ROOT / "results" / "forecast"; OUT.mkdir(parents=True, exist_ok=True)
T = ROOT / "results" / "tables"; T.mkdir(parents=True, exist_ok=True)
sites = {s: pd.read_csv(ROOT / "datasets" / "processed" / f"daily_{slug(s)}.csv", index_col=0, parse_dates=True)
         for s in SITES}
SETTINGS = {"idealised": (0, 0), "operational": (None, 3)}
t0 = time.time()
selection = {}
for name, (le, lp) in SETTINGS.items():
    preds, val, sel = run(sites, le, lp, log=lambda m: print(name, m, round(time.time() - t0), "s"))
    preds.to_pickle(OUT / f"test_preds_{name}.pkl")
    val.to_csv(T / f"e02_validation_grid_{name}.csv", index=False)
    fam = {t: val[val.target == t].groupby("family").val_score.mean().idxmin() for t in ("occ", "amt", "rs")}
    hp = {(k, t): sel[(k, t, fam[t])][1] for k in LEADS for t in ("occ", "amt", "rs")}
    selection[name] = {"family": fam, "hp": {f"{k}|{t}": v for (k, t), v in hp.items()}}
    if name == "operational":
        valp = predict_period(sites, le, lp, fam, hp, list(range(2015, 2022)), [2022, 2023])
        testp = predict_period(sites, le, lp, fam, hp, list(range(2015, 2024)), [2024, 2025])
        oof = []
        for y in range(2015, 2022):
            oof.append(predict_period(sites, le, lp, fam, hp, [x for x in range(2015, 2022) if x != y], [y]))
        pickle.dump({"val": valp, "test": testp, "oof": pd.concat(oof, ignore_index=True)},
                    open(OUT / "scheduler_forecasts_operational.pkl", "wb"))
json.dump(selection, open(ROOT / "models" / "forecast_selection.json", "w"), indent=1)


# ---------------- metrics
def metrics(df):
    rows = []
    for (t, m, k), g in df.groupby(["target", "model", "lead"]):
        g = g.dropna(subset=["pred", "obs"])
        r = {"target": t, "model": m, "lead": k, "n": len(g)}
        if t == "occ":
            yhat = (g.pred >= 0.5).astype(int)
            r.update(brier=np.mean((g.pred - g.obs) ** 2), auc=roc_auc_score(g.obs, g.pred) if g.pred.nunique() > 1 else np.nan,
                     precision=precision_score(g.obs, yhat, zero_division=0), recall=recall_score(g.obs, yhat, zero_division=0),
                     f1=f1_score(g.obs, yhat, zero_division=0))
        else:
            e = g.pred - g.obs
            r.update(mae=e.abs().mean(), rmse=np.sqrt((e ** 2).mean()), r2=r2_score(g.obs, g.pred), mse=(e ** 2).mean(), bias=e.mean())
        rows.append(r)
    m = pd.DataFrame(rows)
    ref = m[m.model == "clim"].set_index(["target", "lead"])
    m["skill_clim"] = [1 - (r.brier if r.target == "occ" else r.mse) /
                       (ref.loc[(r.target, r.lead), "brier"] if r.target == "occ" else ref.loc[(r.target, r.lead), "mse"])
                       for r in m.itertuples()]
    return m


allm = []
for name in SETTINGS:
    p = pd.read_pickle(OUT / f"test_preds_{name}.pkl")
    m = metrics(p); m["setting"] = name; allm.append(m)
allm = pd.concat(allm)


# ---------------- archived NWP on the test period
def nwp_daily(model, site):
    fr = []
    for y in (2024, 2025):
        f = ROOT / "datasets" / "raw" / "nwp_previous_runs" / f"{model}_{slug(site)}_{y}.json"
        if not f.exists():
            continue
        h = pd.DataFrame(json.loads(f.read_text())["hourly"]); h.index = pd.to_datetime(h.pop("time"))
        fr.append(h)
    if not fr:
        return None
    h = pd.concat(fr)
    out = {}
    for k in LEADS:
        pr, sw = h[f"precipitation_previous_day{k}"], h[f"shortwave_radiation_previous_day{k}"]
        cnt = pr.resample("D").count()
        out[("amt", k)] = pr.resample("D").sum(min_count=24).where(cnt == 24)
        out[("rs", k)] = (sw.resample("D").sum(min_count=24) * 3600 / 1e6).where(sw.resample("D").count() == 24)
    return out


nrows = []
for model in ("ecmwf_ifs025", "gfs_seamless"):
    for s in SITES:
        d = nwp_daily(model, s)
        if d is None:
            continue
        obs = sites[s]
        for k in LEADS:
            for t in ("amt", "rs"):
                f = d[(t, k)].dropna()
                f = f[(f.index >= "2024-01-01") & (f.index <= "2025-12-31")]
                o = (obs["rain_ref"] if t == "amt" else obs["rs_power"]).reindex(f.index)
                nrows.append(pd.DataFrame({"site": s, "target_date": f.index, "lead": k, "target": t,
                                           "model": model, "pred": f.values, "obs": o.values}))
nwp = pd.concat(nrows, ignore_index=True).dropna()
occ = nwp[nwp.target == "amt"].copy(); occ["target"] = "occ"
occ["pred"] = (occ.pred >= WET).astype(float); occ["obs"] = (occ.obs >= WET).astype(float)
nwp = pd.concat([nwp, occ], ignore_index=True)
nwp.to_pickle(OUT / "test_nwp.pkl")

# matched comparison: operational ML vs NWP on identical (site, target_date, lead)
op = pd.read_pickle(OUT / "test_preds_operational.pkl")
op = op[op.model.isin(["clim", selection["operational"]["family"]["occ"], selection["operational"]["family"]["amt"],
                       selection["operational"]["family"]["rs"]])]
keys = nwp[["site", "target_date", "lead", "target"]].drop_duplicates()
opm = op.merge(keys, on=["site", "target_date", "lead", "target"])
opm = opm[(opm.target != "occ") | opm.model.isin(["clim", selection["operational"]["family"]["occ"]])]
matched = pd.concat([opm[["site", "target_date", "lead", "target", "model", "pred", "obs"]],
                     nwp.merge(opm[["site", "target_date", "lead", "target"]].drop_duplicates())], ignore_index=True)
mm = metrics(matched); mm["setting"] = "matched_nwp_days"
allm = pd.concat([allm, mm])
allm.round(4).to_csv(T / "e02_forecast_metrics.csv", index=False)


# ---------------- block bootstrap (calendar-month blocks) for lead-1 skill
def boot(df, model, target, n=2000, seed=SEED):
    rng = np.random.default_rng(seed)
    g = df[(df.lead == 1) & (df.target == target)].copy()
    g["blk"] = pd.to_datetime(g.target_date).dt.to_period("M")
    a = g[g.model == model].set_index(["site", "target_date"])
    c = g[g.model == "clim"].set_index(["site", "target_date"])
    j = a.join(c, lsuffix="_m", rsuffix="_c", how="inner")
    j["se_m"], j["se_c"] = (j.pred_m - j.obs_m) ** 2, (j.pred_c - j.obs_c) ** 2
    by = j.groupby("blk_m")[["se_m", "se_c"]].sum()
    vals = []
    for _ in range(n):
        idx = rng.integers(0, len(by), len(by))
        s = by.iloc[idx].sum()
        vals.append(1 - s.se_m / s.se_c)
    return np.percentile(vals, [2.5, 50, 97.5])


brow = []
for name in SETTINGS:
    p = pd.read_pickle(OUT / f"test_preds_{name}.pkl")
    for t in ("occ", "amt", "rs"):
        for mdl in [x for x in p[p.target == t].model.unique() if x != "clim"]:
            lo, md, hi = boot(p, mdl, t)
            brow.append({"setting": name, "target": t, "model": mdl, "skill_p2.5": lo, "skill_p50": md, "skill_p97.5": hi})
pd.DataFrame(brow).round(4).to_csv(T / "e02_lead1_bootstrap.csv", index=False)
print(json.dumps(selection["operational"]["family"]), json.dumps(selection["idealised"]["family"]))
print(allm[allm.lead.isin([1, 3, 7])].round(3).to_string())
print(pd.DataFrame(brow).round(3).to_string())
print("runtime", round(time.time() - t0), "s")
