"""Read-only structural integrity audit of the e02 cpu checkpoints and aggregates (DECISION_LOG D-6B-004).
Exit code 1 on any failure."""
import glob, hashlib, pickle, re, sys
from pathlib import Path
import numpy as np, pandas as pd
R = str(Path(__file__).resolve().parents[1] / "results" / "forecast")
GRID = {"occ": {"logit": 3, "rf": 6}, "amt": {"ridge": 3, "rf": 6}, "rs": {"ridge": 3, "rf": 6}}
ok = True
def fail(m):
    global ok; ok = False; print("FAIL", m)
cks = {}
for f in sorted(glob.glob(R + "/checkpoints/run_*_cpu_lead*.pkl")):
    name = Path(f).name; lead = int(re.search(r"lead(\d)", name).group(1))
    try:
        c = pickle.load(open(f, "rb"))
    except Exception as e:
        fail(f"{name} does not unpickle: {e}"); continue
    cks[name] = c
    p = pd.concat(c["preds"], ignore_index=True); v = pd.DataFrame(c["val"])
    if set(c) != {"selected", "preds", "val", "provenance", "environment"}: fail(f"{name} keys {set(c)}")
    if c["provenance"].get("lead") != lead: fail(f"{name} provenance lead")
    if len(v) != 27 or set(v.lead) != {lead}: fail(f"{name} val rows {len(v)} leads {set(v.lead)}")
    exp_sel = {(lead, t, fm) for t in GRID for fm in GRID[t]}
    if set(c["selected"]) != exp_sel: fail(f"{name} selected keys")
    for (l, t, fm), (sc, hp) in c["selected"].items():
        vv = v[(v.target == t) & (v.family == fm)]
        if len(vv) != GRID[t][fm] or not np.isclose(vv.val_score.min(), sc): fail(f"{name} selection inconsistent {t} {fm}")
    if set(p.lead) != {lead}: fail(f"{name} pred leads")
    for t, g in p.groupby("target"):
        models = set(g.model)
        if models != {"clim", "persist"} | set(GRID[t]): fail(f"{name} {t} models {models}")
        sizes = g.groupby("model").size()
        if sizes.nunique() != 1: fail(f"{name} {t} unequal sizes {sizes.to_dict()}")
        if g.pred.isna().any() or g.obs.isna().any(): fail(f"{name} {t} NaN")
        obs = g.pivot_table(index=["site", "issue"], columns="model", values="obs")
        if not (obs.nunique(axis=1) == 1).all(): fail(f"{name} {t} obs differ between models")
        if (pd.to_datetime(g.issue) < "2024-01-01").any() or (pd.to_datetime(g.target_date) > "2025-12-31").any(): fail(f"{name} test window")
    print(f"{name}: OK rows={len(p)} val={len(v)} sha256={hashlib.sha256(open(f,'rb').read()).hexdigest()[:16]}")
# aggregate file vs its checkpoints
for setting in ("idealised", "operational"):
    f = R + f"/run_{setting}_cpu.pkl"
    try:
        a = pickle.load(open(f, "rb"))
    except FileNotFoundError:
        print(f"run_{setting}_cpu.pkl: not yet written"); continue
    except Exception as e:
        fail(f"run_{setting}_cpu.pkl does not unpickle: {e}"); continue
    parts = [cks[f"run_{setting}_cpu_lead{k}.pkl"] for k in range(1, 8)]
    pc = pd.concat([x for c in parts for x in c["preds"]], ignore_index=True)
    vc = pd.DataFrame([x for c in parts for x in c["val"]])
    sc = {k: v for c in parts for k, v in c["selected"].items()}
    try:
        # Explicit comparison policy (D-6B-004/009): keys, observations and every deterministic model exact; parallel
        # random-forest predictions within atol 1e-10 (thread-order summation noise <= 1.4e-14). String-storage backend
        # (python vs pyarrow) is not data, so text columns are compared as Python objects.
        x, y = a["preds"].reset_index(drop=True), pc
        assert list(x.columns) == list(y.columns), "column names differ"
        keys = ["site", "issue", "target_date", "lead", "target", "model"]
        assert x[keys].astype(object).equals(y[keys].astype(object)), "keys differ"
        assert (x.obs.to_numpy() == y.obs.to_numpy()).all(), "obs differ"
        rf = (x.model == "rf").to_numpy()
        assert (x.pred.to_numpy()[~rf] == y.pred.to_numpy()[~rf]).all(), "deterministic model predictions differ"
        rf_diff = float(np.abs(x.pred.to_numpy()[rf] - y.pred.to_numpy()[rf]).max()) if rf.any() else 0.0
        assert rf_diff <= 1e-10, f"RF predictions differ by {rf_diff}"
        xv, yv = a["val"].reset_index(drop=True), vc
        assert list(xv.columns) == list(yv.columns), "validation columns differ"
        assert xv.drop(columns="val_score").astype(object).equals(yv.drop(columns="val_score").astype(object)), "validation keys differ"
        vrf = (xv.family == "rf").to_numpy()
        assert (xv.val_score.to_numpy()[~vrf] == yv.val_score.to_numpy()[~vrf]).all(), "deterministic validation scores differ"
        assert np.allclose(xv.val_score.to_numpy()[vrf], yv.val_score.to_numpy()[vrf], rtol=1e-12, atol=0), "RF validation scores differ"
        print(f"   exact except RF: max |RF diff| = {rf_diff:.2e}")
        assert a["sel"] == sc
        print(f"run_{setting}_cpu.pkl: OK vs concatenation of its 7 lead checkpoints (policy D-6B-009)")
    except AssertionError as e:
        fail(f"run_{setting}_cpu.pkl differs from checkpoints: {str(e)[:300]}")
print("AUDIT", "PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
