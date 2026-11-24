"""Day-ahead to week-ahead point forecasts of rainfall occurrence, rainfall amount and daily
global irradiance from local predictors only (NASA POWER, issued at the end of day t).

Protocol (fixed a priori, no hyper-parameter tuning on test years):
  * rolling-origin by calendar year: for test year Y, train on issuance days whose *target*
    date is before 1 Jan Y (2001..Y-1); predict all issuance days in Y.
  * direct multi-lead strategy: one model per lead k = 1..7 days.
  * baselines: day-of-year climatology (+-15 d window, training years only) and persistence.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

SEED = 20261124
WET_MM = 1.0
LEADS = range(1, 8)


def doy_climatology(series: pd.Series, train_mask: np.ndarray, half_window: int = 15) -> np.ndarray:
    """Climatological mean for each calendar day (1..366) from training rows only, circular window."""
    s = series[train_mask]
    by = s.groupby(s.index.dayofyear).agg(["sum", "count"]).reindex(range(1, 367), fill_value=0)
    ssum, cnt = by["sum"].to_numpy(), by["count"].to_numpy()
    k = np.arange(-half_window, half_window + 1)
    num = np.array([ssum[(i + k) % 366].sum() for i in range(366)])
    den = np.array([cnt[(i + k) % 366].sum() for i in range(366)])
    return num / np.maximum(den, 1)  # index doy-1


def make_features(df: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=df.index)
    r = df["rain"]
    f["rain0"] = r
    for L in (1, 2):
        f[f"rain{L}"] = r.shift(L)
    for w in (3, 7, 14, 30):
        f[f"rain_s{w}"] = r.rolling(w).sum()
    f["wet7"] = (r >= WET_MM).rolling(7).sum()
    f["rs0"], f["rs1"] = df["rs"], df["rs"].shift(1)
    f["rs_m7"] = df["rs"].rolling(7).mean()
    f["kt0"], f["kt_m3"] = df["kt"], df["kt"].rolling(3).mean()
    f["rs_clear0"] = df["rs_clear"]
    for c in ("tmax", "tmin", "tdew", "rh", "u2", "ps", "qv", "cloud"):
        f[c] = df[c]
    f["dtr"] = df["tmax"] - df["tmin"]
    f["dewdep"] = df["tmean"] - df["tdew"]
    f["dps1"], f["dps3"] = df["ps"].diff(1), df["ps"].diff(3)
    f["dqv3"] = df["qv"].diff(3)
    f["rh_m3"] = df["rh"].rolling(3).mean()
    doy = df.index.dayofyear
    f["doy_s"], f["doy_c"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    return f


def _models():
    return {
        "occ": {
            "logit": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0)),
            "rf": lambda: RandomForestClassifier(n_estimators=200, min_samples_leaf=10, max_features="sqrt",
                                                 n_jobs=-1, random_state=SEED),
            "xgb": lambda: XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                                         colsample_bytree=0.8, n_jobs=-1, random_state=SEED,
                                         eval_metric="logloss"),
        },
        "amt": {
            "rf": lambda: RandomForestRegressor(n_estimators=200, min_samples_leaf=10, max_features="sqrt",
                                                n_jobs=-1, random_state=SEED),
            "xgb": lambda: XGBRegressor(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                                        colsample_bytree=0.8, n_jobs=-1, random_state=SEED),
        },
        "rs": {
            "rf": lambda: RandomForestRegressor(n_estimators=200, min_samples_leaf=10, max_features="sqrt",
                                                n_jobs=-1, random_state=SEED),
            "xgb": lambda: XGBRegressor(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                                        colsample_bytree=0.8, n_jobs=-1, random_state=SEED),
        },
    }


def rolling_origin(df: pd.DataFrame, test_years, log=print) -> pd.DataFrame:
    """Returns long table: issue_date, lead, target_date, target, model, pred, obs."""
    feats = make_features(df)
    out = []
    for Y in test_years:
        log(f"test year {Y}")
        train_rows = df.index.year < Y
        clim = {
            "occ": doy_climatology((df["rain"] >= WET_MM).astype(float), train_rows),
            "amt": doy_climatology(df["rain"], train_rows),
            "rs": doy_climatology(df["rs"], train_rows),
        }
        for k in LEADS:
            tgt_date = df.index + pd.Timedelta(days=k)
            y = {
                "occ": (df["rain"].shift(-k) >= WET_MM).astype(float).where(df["rain"].shift(-k).notna()),
                "amt": df["rain"].shift(-k),
                "rs": df["rs"].shift(-k),
            }
            X = feats.copy()
            tdoy = tgt_date.dayofyear.to_numpy() - 1
            X["clim_occ"], X["clim_amt"], X["clim_rs"] = clim["occ"][tdoy], clim["amt"][tdoy], clim["rs"][tdoy]
            valid = X.notna().all(axis=1).to_numpy()
            tr = valid & (tgt_date < pd.Timestamp(f"{Y}-01-01")) & y["amt"].notna().to_numpy()
            te = valid & (df.index.year == Y) & y["amt"].notna().to_numpy()
            base = pd.DataFrame({"issue_date": df.index[te], "lead": k, "target_date": tgt_date[te]})
            for tname, ms in _models().items():
                obs = y[tname].to_numpy()[te]
                rows = {"clim": clim[tname][tdoy[te]]}
                if tname == "rs":
                    rows["persist"] = df["rs"].to_numpy()[te]
                for mname, ctor in ms.items():
                    m = ctor()
                    m.fit(X[tr], y[tname][tr].astype(int) if tname == "occ" else y[tname][tr])
                    pr = m.predict_proba(X[te])[:, 1] if tname == "occ" else m.predict(X[te])
                    rows[mname] = np.clip(pr, 0, None)
                for mname, pr in rows.items():
                    out.append(base.assign(target=tname, model=mname, pred=pr, obs=obs))
    return pd.concat(out, ignore_index=True)


def et0_climatology(et0: pd.Series, year: int) -> np.ndarray:
    return doy_climatology(et0, et0.index.year < year)
