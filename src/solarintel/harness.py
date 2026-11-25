"""Assemble SeasonInputs for (site, season, year) and run strategies."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from . import config as C
from .acquire import SITES, slug, upazila_centroids
from .data import elevations, power_hourly, soil_params
from .forecast import doy_clim
from .mpc import ss_mpc_decision
from .pv import PVConfig, module_power_hourly
from .scenarios import AnalogPool
from .sim import SeasonInputs, Strategy, rule_decision, simulate
from .sizing import daily_capacity, pump_for_array

ROOT = Path(__file__).resolve().parents[2]
H = 7
TRAIN_YEARS = list(range(2015, 2022))


@lru_cache(maxsize=None)
def site_daily(site: str) -> pd.DataFrame:
    return pd.read_csv(ROOT / "datasets" / "processed" / f"daily_{slug(site)}.csv", index_col=0, parse_dates=True)


@lru_cache(maxsize=None)
def pv_module(site: str, tilt: float = 24.0) -> pd.DataFrame:
    lat, lon = upazila_centroids()[site]
    return module_power_hourly(power_hourly(site), lat, lon, elevations()[site], PVConfig(tilt=tilt))


@dataclass(frozen=True)
class System:
    n_modules: int
    head_static_m: float
    friction_m: float = C.FRICTION_M
    eta_max: float = C.ETA_PUMP_MAX
    tilt: float = 24.0
    start_scale: float = 1.0      # pump start-up threshold multiplier (D-6B-007)


@lru_cache(maxsize=64)
def system_capacity(site: str, sysm: System):
    pump = pump_for_array(sysm.n_modules, C.MODULE_W, sysm.head_static_m, sysm.friction_m, sysm.eta_max,
                          start_scale=sysm.start_scale)
    cap, e, pv, qh, ph = daily_capacity(pv_module(site, sysm.tilt)["p_module_w"], sysm.n_modules, pump)
    return pump, cap, e, pv, qh, ph


@lru_cache(maxsize=64)
def cap_map(site: str, sysm: System) -> IsotonicRegression:
    """Monotone map daily irradiance (MJ m-2) -> daily pump capacity (m3), training years only."""
    _, cap, *_ = system_capacity(site, sysm)
    rs = site_daily(site)["rs_power"]
    j = pd.concat([rs, cap.rename("cap")], axis=1).dropna()
    j = j[j.index.year.isin(TRAIN_YEARS)]
    return IsotonicRegression(out_of_bounds="clip").fit(j["rs_power"], j["cap"])


@lru_cache(maxsize=1)
def _prep_days() -> dict:
    """Per-site, per-season land-preparation window from models/system_design.json (written by e03)."""
    import json
    f = ROOT / "models" / "system_design.json"
    if not f.exists():
        return {}
    d = json.loads(f.read_text())
    return {(s, sn): v for s, r in d.items() for sn, v in r.get("prep_days", {}).items()}


def season_window(name: str, year: int, site: str | None = None):
    from dataclasses import replace
    s, tp = C.season(name, year)
    pd_ = _prep_days().get((site, name)) if site else None
    if pd_:
        s = replace(s, prep_days=int(pd_))
    tp = pd.Timestamp(tp)
    start = tp - pd.Timedelta(days=s.prep_days)
    return s, start, tp, tp + pd.Timedelta(days=s.field_days)


def initial_storage(site: str, date: pd.Timestamp, soil) -> float:
    d = site_daily(site)
    sm = d[["sm_0_to_7cm", "sm_7_to_28cm"]].mean(axis=1)
    tr = sm[sm.index.year.isin(TRAIN_YEARS)]
    lo, hi = tr.quantile(0.02), tr.quantile(0.98)
    rw = float(np.clip((sm.loc[date] - lo) / (hi - lo), 0, 1))
    return (soil.theta_wp + rw * (soil.theta_sat - soil.theta_wp)) * soil.zr_mm


def build_inputs(site: str, season_name: str, year: int, sysm: System, fc_table: pd.DataFrame | None,
                 pool: AnalogPool | None, n_scen: int = 20, soil_kw: dict | None = None, eta_app: float = C.ETA_APP,
                 budget_m3: float = np.inf, oracle: bool = False, fc_scale_rain: float = 1.0,
                 use_prep_window: bool = True):
    season, start, tp, end = season_window(season_name, year, site if use_prep_window else None)
    soil = soil_params(site, **(soil_kw or {}))
    d = site_daily(site)
    dates = pd.date_range(start, end - pd.Timedelta(days=1))
    look = pd.date_range(start, end + pd.Timedelta(days=H))
    n = len(dates)
    pump, cap, e, pv, qh, ph = system_capacity(site, sysm)
    et0_clim = doy_clim(d["et0"], d.index.year.isin(TRAIN_YEARS))
    tgt = np.array([[t + pd.Timedelta(days=k) for k in range(H)] for t in dates])
    fc = {"et0": np.array([et0_clim[pd.DatetimeIndex(r).dayofyear - 1] for r in tgt])}
    rain_obs = d["rain_ref"].reindex(look).to_numpy()
    cap_obs = cap.reindex(look).to_numpy()
    if oracle:
        fc["rain"] = np.array([rain_obs[i:i + H] for i in range(n)])
        fc["rain_scen"] = fc["rain"][:, None, :]
        fc["cap_scen"] = np.array([cap_obs[i:i + H] for i in range(n)])[:, None, :]
        fc["cap_point"] = fc["cap_scen"][:, 0, :]
    else:
        f = fc_table[fc_table.site == site].set_index(["issue", "lead"]).sort_index()
        cm = cap_map(site, sysm)
        rain = np.zeros((n, H)); pw = np.zeros((n, H)); rs = np.zeros((n, H))
        for i, t in enumerate(dates):
            issue = t - pd.Timedelta(days=1)
            for k in range(H):
                try:
                    r = f.loc[(issue, k + 1)]
                    rain[i, k], pw[i, k], rs[i, k] = r.amt_pred * fc_scale_rain, r.p_wet, r.rs_pred
                except KeyError:
                    rain[i, k], pw[i, k], rs[i, k] = np.nan, np.nan, np.nan
        miss = np.isnan(rain)
        if miss.any():   # fall back to climatology where a forecast is unavailable (logged by caller)
            rc = doy_clim(d["rain_ref"], d.index.year.isin(TRAIN_YEARS))
            rsc = doy_clim(d["rs_power"], d.index.year.isin(TRAIN_YEARS))
            pc = doy_clim((d["rain_ref"] >= 1).astype(float), d.index.year.isin(TRAIN_YEARS))
            for i, k in zip(*np.where(miss)):
                doy = tgt[i, k].dayofyear - 1
                rain[i, k], rs[i, k], pw[i, k] = rc[doy], rsc[doy], pc[doy]
        fc["rain"], fc["p_wet"], fc["rs"], fc["missing_fc"] = rain, pw, rs, int(miss.sum())
        rs_s = np.zeros((n, n_scen, H)); rain_s = np.zeros((n, n_scen, H))
        for i, t in enumerate(dates):
            for k in range(H):
                rr, rso = pool.sample(k + 1, tgt[i, k].dayofyear, pw[i, k], rain[i, k], rs[i, k], n_scen)
                rain_s[i, :, k], rs_s[i, :, k] = rr, rso
        fc["rain_scen"] = rain_s
        fc["cap_scen"] = cm.predict(rs_s.ravel()).reshape(rs_s.shape)
        fc["cap_point"] = cm.predict(rs.ravel()).reshape(rs.shape)
    inp = SeasonInputs(dates=dates, n_prep=season.prep_days, rain=rain_obs, et0=d["et0"].reindex(look).to_numpy(),
                       cap_m3=cap_obs, hourly_q=qh.reindex(look).fillna(0).to_numpy(),
                       hourly_p=ph.reindex(look).fillna(0).to_numpy(), pv_kwh=pv.reindex(look).to_numpy(),
                       w0=initial_storage(site, start, soil), fc=fc, area_m2=C.AREA_M2, eta_app=eta_app,
                       budget_m3=budget_m3)
    return season, inp, soil


def decide_fn(name: str):
    if name in ("SS-MPC", "ORACLE"):
        return ss_mpc_decision
    return lambda st, i, j, h, w, kc, lv, inp, soil, budget: rule_decision(st, i, j, h, w, kc, lv, inp, soil)


def run_case(site, season_name, year, sysm, strategies: dict, fc_table, pool, **kw):
    rows, traces = [], {}
    for name, params in strategies.items():
        oracle = name == "ORACLE"
        season, inp, soil = build_inputs(site, season_name, year, sysm, fc_table, pool, oracle=oracle, **kw)
        st = Strategy(name.split("#")[0] if "#" in name else name, dict(params))
        st.name = "SS-MPC" if name.startswith("SS-MPC") or oracle else st.name
        m, tr = simulate(season, inp, st, soil, decide_fn(st.name))
        m.update({"site": site, "season": season_name, "year": year, "strategy": name,
                  "missing_fc": inp.fc.get("missing_fc", 0), "n_log": len(st.log),
                  "mean_p_stress": float(np.mean(list(st.state.get("p_stress", {}).values()) or [np.nan]))})
        rows.append(m)
        traces[name] = (tr, st.log, st.state.get("p_stress", {}))
    return rows, traces
