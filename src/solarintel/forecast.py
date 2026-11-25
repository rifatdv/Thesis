"""Rainfall-occurrence, rainfall-amount and daily-irradiance forecasting with explicit data latency.

Issue time: end of day t. A predictor from a source with publication latency L days is only available up to
day t - L (L = 0 is the idealised setting). Target day: t + k, k = 1..7 (direct multi-lead models).
Split: train 2015-2021, validation 2022-2023 (hyper-parameter grid), test 2024-2025 (frozen; refit on 2015-2023).
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

SEED = 20261124
WET = 1.0
LEADS = range(1, 8)
TRAIN = ("2015-01-01", "2021-12-31")
VAL = ("2022-01-01", "2023-12-31")
TEST = ("2024-01-01", "2025-12-31")
# XGBoost device (docs/DECISION_LOG.md D-001): "cpu" (default, original) or "cuda" (Colab T4)
XGB_DEVICE = os.environ.get("SI_XGB_DEVICE", "cpu")
# Bump whenever the computation inside run()/predict_period() changes; checkpoints from another version are rejected.
COMPUTE_VERSION = "e02-v1"


class StaleCheckpoint(RuntimeError):
    """A checkpoint whose provenance does not match the current data/configuration (DECISION_LOG D-6B-004)."""


def atomic_pickle(obj, path: Path) -> None:
    """Write via a process-unique temporary file + os.replace, so readers never see a partial file and two writers
    never share a temporary file."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        pickle.dump(obj, f); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def data_fingerprint(sites: dict[str, pd.DataFrame]) -> str:
    """SHA-256 over the exact model inputs (site order, index, columns, values)."""
    h = hashlib.sha256()
    for name, df in sites.items():
        h.update(name.encode()); h.update(pd.util.hash_pandas_object(df, index=True).to_numpy().tobytes())
        h.update(",".join(df.columns).encode())
    return h.hexdigest()


def provenance(sites, lat_e5l, lat_pow, families, baselines) -> dict:
    """Fields that must match for a checkpoint to be reused. Execution-environment fields are recorded separately."""
    grid = {t: {f: g for f, g in MODEL_GRID[t].items() if families is None or f in families} for t in MODEL_GRID}
    return {"compute_version": COMPUTE_VERSION, "data_sha256": data_fingerprint(sites), "lat_e5l": lat_e5l,
            "lat_pow": lat_pow, "families": sorted(families) if families else "all", "baselines": baselines,
            "seed": SEED, "grid": json.dumps(grid, sort_keys=True), "split": [TRAIN, VAL, TEST]}


def environment() -> dict:
    import platform
    import sklearn
    import xgboost
    return {"python": platform.python_version(), "os": platform.platform(), "numpy": np.__version__,
            "pandas": pd.__version__, "sklearn": sklearn.__version__, "xgboost": xgboost.__version__,
            "xgb_device": XGB_DEVICE}


def check_provenance(c: dict, prov: dict, name: str) -> None:
    got = c.get("provenance")
    if got is None:
        raise StaleCheckpoint(f"{name}: no provenance (pre-D-6B-004 checkpoint; adopt it after verification)")
    bad = [k for k in prov if json.dumps(got.get(k), default=str) != json.dumps(prov[k], default=str)]
    if bad:
        raise StaleCheckpoint(f"{name}: provenance mismatch in {bad}")

# predictor groups by source -> latency key
ERA5L_COLS = ["rain_era5", "tmax", "tmin", "tdew", "rh", "u10", "sm_0_to_7cm", "sm_7_to_28cm"]
POWER_COLS = ["rs_power", "kt", "cloud", "ps", "qv", "rain_power"]


def doy_clim(s: pd.Series, mask, half: int = 15) -> np.ndarray:
    x = s[mask].dropna()
    g = x.groupby(x.index.dayofyear).agg(["sum", "count"]).reindex(range(1, 367), fill_value=0)
    k = np.arange(-half, half + 1)
    num = np.array([g["sum"].to_numpy()[(i + k) % 366].sum() for i in range(366)])
    den = np.array([g["count"].to_numpy()[(i + k) % 366].sum() for i in range(366)])
    return num / np.maximum(den, 1)


def features(df: pd.DataFrame, lat_e5l: int | None, lat_pow: int) -> pd.DataFrame:
    """Predictors available at the end of day t given latencies (days) for ERA5/ERA5-Land and POWER.
    lat_e5l=None excludes the ERA5/ERA5-Land group (operational setting: ERA5-Land is released with a
    2-3 month delay, Munoz-Sabater et al. 2021); POWER rainfall and meteorology are then used instead."""
    f = pd.DataFrame(index=df.index)
    p = df[POWER_COLS + ["tmax_power", "tmin_power", "tdew_power", "rh_power", "u2_power"]].shift(lat_pow)
    if lat_e5l is None:
        e = pd.DataFrame({"rain_era5": p["rain_power"], "tmax": p["tmax_power"], "tmin": p["tmin_power"],
                          "tdew": p["tdew_power"], "rh": p["rh_power"], "u10": p["u2_power"]}, index=df.index)
        soil_cols = []
    else:
        e = df[ERA5L_COLS].shift(lat_e5l)
        soil_cols = ["sm_0_to_7cm", "sm_7_to_28cm"]
    r = e["rain_era5"]
    f["rain0"], f["rain1"] = r, r.shift(1)
    for w in (3, 7, 15, 30):
        f[f"rain_s{w}"] = r.rolling(w).sum()
    f["wet7"] = (r >= WET).rolling(7).sum()
    for c in ["tmax", "tmin", "tdew", "rh", "u10"] + soil_cols:
        f[c] = e[c]
    f["dtr"] = e["tmax"] - e["tmin"]
    f["dewdep"] = (e["tmax"] + e["tmin"]) / 2 - e["tdew"]
    f["drh3"] = e["rh"].diff(3)
    f["rs0"], f["rs_m3"], f["rs_m7"] = p["rs_power"], p["rs_power"].rolling(3).mean(), p["rs_power"].rolling(7).mean()
    f["kt0"], f["cloud0"], f["cloud_m3"] = p["kt"], p["cloud"], p["cloud"].rolling(3).mean()
    f["ps0"], f["dps1"], f["dps3"] = p["ps"], p["ps"].diff(1), p["ps"].diff(3)
    f["qv0"], f["dqv3"] = p["qv"], p["qv"].diff(3)
    d = df.index.dayofyear
    f["doy_s"], f["doy_c"] = np.sin(2 * np.pi * d / 365.25), np.cos(2 * np.pi * d / 365.25)
    return f


MODEL_GRID = {
    "occ": {
        "logit": [{"C": c} for c in (0.05, 0.5, 5.0)],
        "rf": [{"min_samples_leaf": l, "max_features": m} for l, m in itertools.product((5, 20, 50), ("sqrt", 0.5))],
        "xgb": [{"max_depth": d, "learning_rate": lr} for d, lr in itertools.product((2, 4, 6), (0.03, 0.1))],
    },
    "amt": {
        "ridge": [{"alpha": a} for a in (0.1, 10.0, 100.0)],
        "rf": [{"min_samples_leaf": l, "max_features": m} for l, m in itertools.product((5, 20, 50), ("sqrt", 0.5))],
        "xgb": [{"max_depth": d, "learning_rate": lr} for d, lr in itertools.product((2, 4, 6), (0.03, 0.1))],
    },
}
MODEL_GRID["rs"] = MODEL_GRID["amt"]


def make_model(target: str, name: str, hp: dict):
    if target == "occ":
        if name == "logit":
            return make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, **hp))
        if name == "rf":
            return RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=SEED, **hp)
        return XGBClassifier(n_estimators=400, subsample=0.8, colsample_bytree=0.8, n_jobs=-1, random_state=SEED,
                             eval_metric="logloss", tree_method="hist", device=XGB_DEVICE, **hp)
    if name == "ridge":
        return make_pipeline(StandardScaler(), Ridge(**hp))
    if name == "rf":
        return RandomForestRegressor(n_estimators=300, n_jobs=-1, random_state=SEED, **hp)
    return XGBRegressor(n_estimators=400, subsample=0.8, colsample_bytree=0.8, n_jobs=-1, random_state=SEED,
                        tree_method="hist", device=XGB_DEVICE, **hp)


def score(target, y, p):
    if target == "occ":
        return float(np.mean((p - y) ** 2))          # Brier score (lower is better)
    return float(np.mean((p - y) ** 2))              # MSE (lower is better)


def build_design(sites: dict[str, pd.DataFrame], lead: int, lat_e5l: int, lat_pow: int,
                 clim_mask_end: str) -> pd.DataFrame:
    """Stack all sites; adds target columns and climatology (fitted on data up to clim_mask_end)."""
    rows = []
    for i, (name, df) in enumerate(sites.items()):
        X = features(df, lat_e5l, lat_pow)
        tgt_date = df.index + pd.Timedelta(days=lead)
        m = df.index <= pd.Timestamp(clim_mask_end)
        tdoy = tgt_date.dayofyear.to_numpy() - 1
        X["clim_occ"] = doy_clim((df["rain_ref"] >= WET).astype(float).where(df["rain_ref"].notna()), m)[tdoy]
        X["clim_amt"] = doy_clim(df["rain_ref"], m)[tdoy]
        X["clim_rs"] = doy_clim(df["rs_power"], m)[tdoy]
        for j, s in enumerate(sites):
            X[f"site_{j}"] = float(i == j)
        X["y_amt"] = df["rain_ref"].shift(-lead)
        X["y_occ"] = (X["y_amt"] >= WET).astype(float).where(X["y_amt"].notna())
        X["y_rs"] = df["rs_power"].shift(-lead)
        X["persist_rs"] = df["rs_power"].shift(lat_pow)
        X["persist_amt"] = (df["rain_power"].shift(lat_pow) if lat_e5l is None else df["rain_era5"].shift(lat_e5l))
        X["site"], X["issue"], X["target_date"], X["lead"] = name, df.index, tgt_date, lead
        rows.append(X)
    return pd.concat(rows, ignore_index=True)


META_COLS = ["y_amt", "y_occ", "y_rs", "persist_rs", "persist_amt", "site", "issue", "target_date", "lead"]


def run(sites: dict[str, pd.DataFrame], lat_e5l: int, lat_pow: int, log=print, families: set[str] | None = None,
        baselines: bool = True, ckpt_dir: Path | None = None, tag: str = ""):
    """Validation grid search per target/model family, then test evaluation (refit on 2015-2023).
    families: restrict to these model families (None = all); baselines: include clim/persist predictions.
    ckpt_dir: if given, each lead is checkpointed and skipped on resume (the computation per lead is unchanged)."""
    selected, preds, val_table = {}, [], []
    fams = lambda target: [f for f in MODEL_GRID[target] if families is None or f in families]  # noqa: E731
    prov = provenance(sites, lat_e5l, lat_pow, families, baselines)
    for lead in LEADS:
        ck = Path(ckpt_dir) / f"run_{tag}_lead{lead}.pkl" if ckpt_dir else None
        if ck is not None and ck.exists():
            c = pickle.load(open(ck, "rb"))
            check_provenance(c, {**prov, "lead": lead}, ck.name)
            selected.update(c["selected"]); preds += c["preds"]; val_table += c["val"]
            log(f"lead {lead}: loaded checkpoint {ck.name}")
            continue
        n_p, n_v, sel_lead = len(preds), len(val_table), {}
        D = build_design(sites, lead, lat_e5l, lat_pow, TRAIN[1])
        Xcols = [c for c in D.columns if c not in META_COLS]
        ok = D[Xcols + ["y_amt", "y_rs"]].notna().all(axis=1)
        tr = ok & (D.target_date <= TRAIN[1])
        va = ok & (D.issue >= VAL[0]) & (D.target_date <= VAL[1])
        for target in ("occ", "amt", "rs"):
            y = D[f"y_{target}"]
            for fam in fams(target):
                grid = MODEL_GRID[target][fam]
                best = None
                for hp in grid:
                    m = make_model(target, fam, hp).fit(D.loc[tr, Xcols], y[tr].astype(int) if target == "occ" else y[tr])
                    p = m.predict_proba(D.loc[va, Xcols])[:, 1] if target == "occ" else m.predict(D.loc[va, Xcols])
                    sc = score(target, y[va].to_numpy(), np.clip(p, 0, None))
                    val_table.append({"lead": lead, "target": target, "family": fam, "hp": json.dumps(hp), "val_score": sc})
                    if best is None or sc < best[0]:
                        best = (sc, hp)
                selected[(lead, target, fam)] = best
                sel_lead[(lead, target, fam)] = best
        log(f"lead {lead}: validation done")
        # refit selected configs on train+val, predict test
        D2 = build_design(sites, lead, lat_e5l, lat_pow, VAL[1])
        ok2 = D2[Xcols + ["y_amt", "y_rs"]].notna().all(axis=1)
        trv = ok2 & (D2.target_date <= VAL[1])
        te = ok2 & (D2.issue >= TEST[0]) & (D2.target_date <= TEST[1])
        base = D2.loc[te, ["site", "issue", "target_date", "lead"]].copy()
        for target in ("occ", "amt", "rs"):
            y = D2[f"y_{target}"]
            obs = y[te].to_numpy()
            out = {}
            if baselines:
                out["clim"] = D2.loc[te, f"clim_{target}"].to_numpy()
                if target == "rs":
                    out["persist"] = D2.loc[te, "persist_rs"].to_numpy()
                if target == "amt":
                    out["persist"] = D2.loc[te, "persist_amt"].to_numpy()
                if target == "occ":
                    out["persist"] = (D2.loc[te, "persist_amt"] >= WET).astype(float).to_numpy()
            for fam in fams(target):
                hp = selected[(lead, target, fam)][1]
                m = make_model(target, fam, hp).fit(D2.loc[trv, Xcols], y[trv].astype(int) if target == "occ" else y[trv])
                out[fam] = (m.predict_proba(D2.loc[te, Xcols])[:, 1] if target == "occ" else m.predict(D2.loc[te, Xcols]))
            for fam, p in out.items():
                preds.append(base.assign(target=target, model=fam, pred=np.clip(p, 0, None), obs=obs))
        if ck is not None:
            atomic_pickle({"selected": sel_lead, "preds": preds[n_p:], "val": val_table[n_v:],
                           "provenance": {**prov, "lead": lead}, "environment": environment()}, ck)
    return pd.concat(preds, ignore_index=True), pd.DataFrame(val_table), selected


def predict_period(sites: dict[str, pd.DataFrame], lat_e5l, lat_pow: int, fam: dict, hp: dict,
                   train_years: list[int], pred_years: list[int], targets=("occ", "amt", "rs")) -> pd.DataFrame:
    """Fit the chosen family/hyper-parameters (per target and lead) on issue days whose target date lies in
    train_years and predict all issue days whose target lies in pred_years. Climatology uses train_years only.
    Returns wide table: site, issue, target_date, lead, p_wet, amt_pred, rs_pred, rain_obs, rs_obs."""
    out = []
    for lead in LEADS:
        D = build_design(sites, lead, lat_e5l, lat_pow, f"{max(train_years)}-12-31")
        # recompute climatology from train years only (build_design uses data up to the given end date)
        Xcols = [c for c in D.columns if c not in META_COLS]
        ok = D[Xcols + ["y_amt", "y_rs"]].notna().all(axis=1)
        ty = D.target_date.dt.year
        tr = ok & ty.isin(train_years)
        pr = ok & ty.isin(pred_years) & D.issue.dt.year.isin(pred_years + [min(pred_years) - 1])
        res = D.loc[pr, ["site", "issue", "target_date", "lead"]].copy()
        for target, col in (("occ", "p_wet"), ("amt", "amt_pred"), ("rs", "rs_pred")):
            if target not in targets:
                continue
            y = D[f"y_{target}"]
            m = make_model(target, fam[target], hp[(lead, target)]).fit(
                D.loc[tr, Xcols], y[tr].astype(int) if target == "occ" else y[tr])
            p = m.predict_proba(D.loc[pr, Xcols])[:, 1] if target == "occ" else m.predict(D.loc[pr, Xcols])
            res[col] = np.clip(p, 0, None)
        res["rain_obs"], res["rs_obs"] = D.loc[pr, "y_amt"].to_numpy(), D.loc[pr, "y_rs"].to_numpy()
        out.append(res)
    return pd.concat(out, ignore_index=True)
