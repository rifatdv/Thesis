"""Synthetic-data checks of the hardware split and checkpoint/resume logic (DECISION_LOG D-001).
No research data are used, so no test-period outcome is computed."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import solarintel.forecast as F  # noqa: E402


def fake_sites(n=2):
    idx = pd.date_range("2015-01-01", "2025-12-31", freq="D")
    rng = np.random.default_rng(0)
    cols = F.ERA5L_COLS + F.POWER_COLS + ["tmax_power", "tmin_power", "tdew_power", "rh_power", "u2_power"]
    out = {}
    for i in range(n):
        df = pd.DataFrame(rng.gamma(2.0, 2.0, size=(len(idx), len(cols))), index=idx, columns=cols)
        df["rain_ref"] = np.where(rng.random(len(idx)) < 0.3, rng.gamma(1.5, 8.0, len(idx)), 0.0)
        out[f"s{i}"] = df
    return out


def _small_grid(monkeypatch):
    monkeypatch.setattr(F, "LEADS", [1, 2])
    grid = {"occ": {"logit": [{"C": 0.5}], "xgb": [{"max_depth": 2, "learning_rate": 0.1}]},
            "amt": {"ridge": [{"alpha": 1.0}], "xgb": [{"max_depth": 2, "learning_rate": 0.1}]}}
    grid["rs"] = grid["amt"]
    monkeypatch.setattr(F, "MODEL_GRID", grid)


def test_split_equals_joint_and_resume(tmp_path, monkeypatch):
    _small_grid(monkeypatch)
    sites = fake_sites()
    pj, vj, sj = F.run(sites, 0, 0, log=lambda m: None)
    pc, vc, sc = F.run(sites, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
    pg, vg, sg = F.run(sites, 0, 0, log=lambda m: None, families={"xgb"}, baselines=False, ckpt_dir=tmp_path, tag="g")
    key = ["site", "issue", "lead", "target", "model"]
    a = pj.sort_values(key).reset_index(drop=True)
    b = pd.concat([pc, pg]).sort_values(key).reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)                       # same machine: split == joint run
    assert {**sc, **sg} == sj
    assert len(list(tmp_path.glob("run_c_lead*.pkl"))) == 2
    pr, vr, sr = F.run(sites, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
    pd.testing.assert_frame_equal(pr.reset_index(drop=True), pc.reset_index(drop=True))  # resumed from checkpoints
    assert sr == sc and len(vr) == len(vc)
    assert set(pg.model) == {"xgb"} and {"clim", "persist"} <= set(pc.model)


def test_stale_and_unprovenanced_checkpoints_are_rejected(tmp_path, monkeypatch):
    import pickle
    import pytest
    _small_grid(monkeypatch)
    sites = fake_sites()
    F.run(sites, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
    changed = {k: v.copy() for k, v in sites.items()}
    changed["s0"].iloc[100, 0] += 1.0                       # one changed input value
    with pytest.raises(F.StaleCheckpoint, match="data_sha256"):
        F.run(changed, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
    with pytest.raises(F.StaleCheckpoint, match="lat_pow"):  # different latency setting, same tag
        F.run(sites, 0, 3, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
    ck = tmp_path / "run_c_lead1.pkl"
    c = pickle.load(open(ck, "rb")); c.pop("provenance"); pickle.dump(c, open(ck, "wb"))
    with pytest.raises(F.StaleCheckpoint, match="no provenance"):
        F.run(sites, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")


def test_grid_change_rejected_and_partial_write_recovery(tmp_path, monkeypatch):
    import pickle
    import pytest
    _small_grid(monkeypatch)
    sites = fake_sites()
    p1, _, _ = F.run(sites, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
    # a crashed writer leaves a partial temp file; it must be ignored and must not corrupt the checkpoint
    (tmp_path / "run_c_lead1.pkl.9999.tmp").write_bytes(b"\x80\x05partial")
    p2, _, _ = F.run(sites, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
    pd.testing.assert_frame_equal(p1, p2)
    F.atomic_pickle({"x": 1}, tmp_path / "a.pkl")
    assert pickle.load(open(tmp_path / "a.pkl", "rb")) == {"x": 1} and not list(tmp_path.glob("a.pkl.*.tmp"))
    F.MODEL_GRID["occ"]["logit"] = [{"C": 5.0}]
    with pytest.raises(F.StaleCheckpoint, match="grid"):
        F.run(sites, 0, 0, log=lambda m: None, families={"logit", "ridge"}, ckpt_dir=tmp_path, tag="c")
