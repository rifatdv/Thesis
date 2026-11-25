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
from solarintel.forecast import (LEADS, MODEL_GRID, SEED, WET, XGB_DEVICE, StaleCheckpoint, atomic_pickle,  # noqa: E402
                                 check_provenance, environment, predict_period, provenance, run)

OUT = ROOT / "results" / "forecast"; OUT.mkdir(parents=True, exist_ok=True)
T = ROOT / "results" / "tables"; T.mkdir(parents=True, exist_ok=True)
# Inputs must match the frozen processed datasets (datasets/metadata/processed_freeze_sha256.json, D-6B-004)
import hashlib  # noqa: E402
FREEZE = json.load(open(ROOT / "datasets" / "metadata" / "processed_freeze_sha256.json"))["files"]
for s in SITES:
    fn = f"daily_{slug(s)}.csv"
    if hashlib.sha256((ROOT / "datasets" / "processed" / fn).read_bytes()).hexdigest() != FREEZE[fn]["sha256"]:
        raise SystemExit(f"{fn} differs from the frozen manifest - refusing to run (D-6B-004)")
sites = {s: pd.read_csv(ROOT / "datasets" / "processed" / f"daily_{slug(s)}.csv", index_col=0, parse_dates=True)
         for s in SITES}
SETTINGS = {"idealised": (0, 0), "operational": (None, 3)}
# Execution parts (docs/DECISION_LOG.md D-001): model families are split by hardware; every part is resumable.
#   cpu       : logistic / ridge / RF grid + test refits, clim/persist baselines          (local CPU)
#   gpu       : XGBoost grid + test refits                                               (Colab T4, SI_XGB_DEVICE=cuda)
#   select    : merge cpu+gpu, validation-based family selection -> models/forecast_selection.json
#   sched_cpu / sched_gpu : scheduler forecast sets for targets whose selected family runs on that hardware
#   final     : merge scheduler sets, metrics, NWP comparison, bootstrap
#   adopt_cpu : one-off - attach provenance to the pre-D-6B-004 cpu outputs after their recompute verification
#   all       : every part in sequence on one machine
PART = sys.argv[1] if len(sys.argv) > 1 else "all"
GPU_FAMS, CPU_FAMS = {"xgb"}, {"logit", "ridge", "rf"}
CK = OUT / "checkpoints"; CK.mkdir(parents=True, exist_ok=True)
SEL_PATH = ROOT / "models" / "forecast_selection.json"
t0 = time.time()


def part_run(part):
    assert part != "gpu" or XGB_DEVICE == "cuda", "gpu part requires SI_XGB_DEVICE=cuda (DECISION_LOG D-001)"
    for name, (le, lp) in SETTINGS.items():
        f = OUT / f"run_{name}_{part}.pkl"
        fams = GPU_FAMS if part == "gpu" else CPU_FAMS
        prov = provenance(sites, le, lp, fams, part == "cpu")
        if f.exists():
            check_provenance(pickle.load(open(f, "rb")), prov, f.name)
            print(name, part, "already complete (provenance OK):", f.name); continue
        preds, val, sel = run(sites, le, lp, log=lambda m: print(name, part, m, round(time.time() - t0), "s", flush=True),
                              families=fams, baselines=(part == "cpu"), ckpt_dir=CK, tag=f"{name}_{part}")
        atomic_pickle({"preds": preds, "val": val, "sel": sel, "provenance": prov, "environment": environment()}, f)


def part_adopt_cpu():
    """Attach provenance to cpu outputs written before D-6B-004. Only valid because these files were verified by an
    independent recompute on the frozen data (6 of 14 leads; |diff| <= 1.1e-14, RF parallel summation order)."""
    note = ("adopted 2026-11-25 after recompute verification on frozen data: idealised/operational leads 1, 2, 7 "
            "identical within atol 1e-10 (RF n_jobs=-1 summation-order noise <= 1.1e-14); DECISION_LOG D-6B-004")
    for name, (le, lp) in SETTINGS.items():
        prov = provenance(sites, le, lp, CPU_FAMS, True)
        for lead in LEADS:
            ck = CK / f"run_{name}_cpu_lead{lead}.pkl"
            c = pickle.load(open(ck, "rb"))
            if "provenance" in c:
                check_provenance(c, {**prov, "lead": lead}, ck.name); continue
            c.update(provenance={**prov, "lead": lead}, environment={**environment(), "adopted": note})
            atomic_pickle(c, ck)
        f = OUT / f"run_{name}_cpu.pkl"
        c = pickle.load(open(f, "rb"))
        if "provenance" not in c:
            c.update(provenance=prov, environment={**environment(), "adopted": note}); atomic_pickle(c, f)
        print(name, "cpu outputs carry provenance")


def part_select():
    selection = {}
    for name in SETTINGS:
        parts = [pickle.load(open(OUT / f"run_{name}_{p}.pkl", "rb")) for p in ("cpu", "gpu")]
        le, lp = SETTINGS[name]
        check_provenance(parts[0], provenance(sites, le, lp, CPU_FAMS, True), f"run_{name}_cpu.pkl")
        check_provenance(parts[1], provenance(sites, le, lp, GPU_FAMS, False), f"run_{name}_gpu.pkl")
        if parts[1]["environment"]["xgb_device"] != "cuda":
            raise StaleCheckpoint(f"run_{name}_gpu.pkl was not produced with SI_XGB_DEVICE=cuda (D-001)")
        preds = pd.concat([x["preds"] for x in parts], ignore_index=True)
        val = pd.concat([x["val"] for x in parts], ignore_index=True)
        sel = {**parts[0]["sel"], **parts[1]["sel"]}
        preds.to_pickle(OUT / f"test_preds_{name}.pkl")
        val.to_csv(T / f"e02_validation_grid_{name}.csv", index=False)
        fam = {t: val[val.target == t].groupby("family").val_score.mean().idxmin() for t in ("occ", "amt", "rs")}
        hp = {(k, t): sel[(k, t, fam[t])][1] for k in LEADS for t in ("occ", "amt", "rs")}
        selection[name] = {"family": fam, "hp": {f"{k}|{t}": v for (k, t), v in hp.items()}}
    json.dump(selection, open(SEL_PATH, "w"), indent=1)
    print("selection", json.dumps({k: v["family"] for k, v in selection.items()}))


def sched_jobs():
    jobs = {"val": (list(range(2015, 2022)), [2022, 2023]), "test": (list(range(2015, 2024)), [2024, 2025])}
    for y in range(2015, 2022):
        jobs[f"oof{y}"] = ([x for x in range(2015, 2022) if x != y], [y])
    return jobs


def part_sched(part):
    assert part != "sched_gpu" or XGB_DEVICE == "cuda", "sched_gpu requires SI_XGB_DEVICE=cuda"
    sj = json.load(open(SEL_PATH))["operational"]
    le, lp = SETTINGS["operational"]
    fam = sj["family"]
    hp = {(int(k.split("|")[0]), k.split("|")[1]): v for k, v in sj["hp"].items()}
    tg = tuple(t for t in ("occ", "amt", "rs") if (fam[t] in GPU_FAMS) == (part == "sched_gpu"))
    if not tg:
        print(part, "no targets selected for this hardware"); return
    for key, (tr, pr) in sched_jobs().items():
        f = CK / f"sched_{part}_{key}.pkl"
        sprov = {**provenance(sites, le, lp, None, False), "selection": json.dumps(sj, sort_keys=True),
                 "targets": list(tg), "train_years": tr, "pred_years": pr}
        if f.exists():
            check_provenance(pickle.load(open(f, "rb")), sprov, f.name); continue
        atomic_pickle({"frame": predict_period(sites, le, lp, fam, hp, tr, pr, targets=tg), "provenance": sprov,
                       "environment": environment()}, f)
        print(part, key, "done", round(time.time() - t0), "s", flush=True)


def merge_sched():
    keys, cols = ["site", "issue", "target_date", "lead"], ["p_wet", "amt_pred", "rs_pred"]
    out = {}
    for key in sched_jobs():
        fr = [pickle.load(open(CK / f"sched_{p}_{key}.pkl", "rb"))["frame"] for p in ("sched_cpu", "sched_gpu")
              if (CK / f"sched_{p}_{key}.pkl").exists()]
        m = fr[0]
        for g in fr[1:]:
            m = m.merge(g[keys + [c for c in cols if c in g]], on=keys, how="inner", validate="one_to_one")
            assert len(m) == len(fr[0]) == len(g), "scheduler forecast sets do not align"
        out[key] = m[keys + cols + ["rain_obs", "rs_obs"]]
    atomic_pickle({"val": out["val"], "test": out["test"],
                   "oof": pd.concat([out[f"oof{y}"] for y in range(2015, 2022)], ignore_index=True)},
                  OUT / "scheduler_forecasts_operational.pkl")


steps = {"all": ["cpu", "gpu", "select", "sched_cpu", "sched_gpu", "final"]}.get(PART, [PART])
for st in steps:
    if st in ("cpu", "gpu"):
        part_run(st)
    elif st == "select":
        part_select()
    elif st in ("sched_cpu", "sched_gpu"):
        part_sched(st)
    elif st == "adopt_cpu":
        part_adopt_cpu()
if "final" not in steps:
    sys.exit(0)
merge_sched()
selection = json.load(open(SEL_PATH))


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
