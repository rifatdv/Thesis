"""Stage 5b: feature importance of the validation-selected forecasting models (no test data used).
For each latency setting, target (occ, amt, rs) and lead (1, 3, 7): the selected family with its selected
hyper-parameters (models/forecast_selection.json) is fitted on training issue days (target 2015-2021) and permutation
importance (sklearn, n_repeats=10, seed 20261124) is computed on the validation period 2022-2023 with the selection
score (Brier for occ, MSE otherwise). XGBoost runs on the device in SI_XGB_DEVICE (D-001).
Output: results/tables/e02b_feature_importance.csv"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.acquire import SITES, slug  # noqa: E402
from solarintel.forecast import META_COLS, SEED, TRAIN, VAL, XGB_DEVICE, build_design, make_model  # noqa: E402

sel = json.load(open(ROOT / "models" / "forecast_selection.json"))
sites = {s: pd.read_csv(ROOT / "datasets" / "processed" / f"daily_{slug(s)}.csv", index_col=0, parse_dates=True) for s in SITES}
SETTINGS = {"idealised": (0, 0), "operational": (None, 3)}
rows = []
for name, (le, lp) in SETTINGS.items():
    for lead in (1, 3, 7):
        D = build_design(sites, lead, le, lp, TRAIN[1])
        Xcols = [c for c in D.columns if c not in META_COLS]
        ok = D[Xcols + ["y_amt", "y_rs"]].notna().all(axis=1)
        tr, va = ok & (D.target_date <= TRAIN[1]), ok & (D.issue >= VAL[0]) & (D.target_date <= VAL[1])
        for t in ("occ", "amt", "rs"):
            fam, hp = sel[name]["family"][t], sel[name]["hp"][f"{lead}|{t}"]
            if fam == "xgb" and XGB_DEVICE != "cuda":
                print(f"skip {name} lead {lead} {t}: selected family xgb requires SI_XGB_DEVICE=cuda (D-001)"); continue
            y = D[f"y_{t}"]
            ytr, yva = (y[tr].astype(int), y[va].astype(int)) if t == "occ" else (y[tr], y[va])
            m = make_model(t, fam, hp).fit(D.loc[tr, Xcols], ytr)
            scoring = "neg_brier_score" if t == "occ" else "neg_mean_squared_error"
            pi = permutation_importance(m, D.loc[va, Xcols], yva, scoring=scoring, n_repeats=10, random_state=SEED, n_jobs=1)
            for c, mu, sd in zip(Xcols, pi.importances_mean, pi.importances_std):
                rows.append({"setting": name, "lead": lead, "target": t, "family": fam, "feature": c,
                             "importance_mean": mu, "importance_std": sd, "scoring": scoring})
            print(name, lead, t, fam, "done", flush=True)
out = pd.DataFrame(rows)
out.to_csv(ROOT / "results" / "tables" / "e02b_feature_importance.csv", index=False)
print(out.sort_values("importance_mean", ascending=False).groupby(["setting", "target"]).head(5).to_string(index=False))
