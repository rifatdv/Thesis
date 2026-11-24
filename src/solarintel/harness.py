"""Glue: aligns weather, PV pump capacity and out-of-sample forecasts into scheduler Inputs;
conventional PV sizing; batch runner."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from .config import ELEV_M, LAT, SEASONS, Params
from .et0 import et0_from_power
from .forecast import doy_climatology
from .paddy import kc_curve
from .pv_pump import daily_pump_capacity, hydraulic_energy_kwh
from .scheduler import Inputs, Strategy, simulate
from .weather import power_daily

ROOT = Path(__file__).resolve().parents[2]
H = 7
TRAIN_END = 2014  # last training year for design sizing


@lru_cache(maxsize=1)
def weather() -> pd.DataFrame:
    df = power_daily().copy()
    df["et0"] = et0_from_power(df, LAT, ELEV_M)
    return df


@lru_cache(maxsize=1)
def forecasts() -> pd.DataFrame:
    return pd.read_pickle(ROOT / "results" / "e01_forecasts.pkl")


@lru_cache(maxsize=16)
def _fc_matrix(target: str, model: str) -> pd.DataFrame:
    f = forecasts()
    f = f[(f.target == target) & (f.model == model)]
    return f.pivot(index="issue_date", columns="lead", values="pred").sort_index()


def season_dates(season_name: str, year: int) -> tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp]:
    s = SEASONS[season_name]
    tp = pd.Timestamp(f"{year}-{s.transplant_mmdd}")
    return tp - pd.Timedelta(days=s.prep_days), tp, tp + pd.Timedelta(days=s.field_days)


def capacity(p: Params, kwp: float) -> pd.DataFrame:
    base = _capacity_per_kwp(p.pv, p.pump)
    return base * kwp  # exact: flow, energy scale linearly with kWp (pump rated power tied to kWp)


@lru_cache(maxsize=64)
def _capacity_per_kwp(pv, pump) -> pd.DataFrame:
    return daily_pump_capacity(Params(pv=pv, pump=pump), 1.0)


@lru_cache(maxsize=64)
def _vmax_map(pv, pump, year: int) -> IsotonicRegression:
    """Monotone map daily irradiance (MJ m-2) -> pumpable volume per kWp, fit on years < year."""
    cap = _capacity_per_kwp(pv, pump)
    w = weather()
    j = cap.join(w["rs"], how="inner")
    j = j[j.index.year < year]
    return IsotonicRegression(out_of_bounds="clip").fit(j["rs"], j["v_max"])


def build_inputs(season_name: str, year: int, p: Params, kwp: float, fsource: str = "ml") -> Inputs:
    w = weather()
    cap = capacity(p, kwp)
    start, tp, end = season_dates(season_name, year)
    dates = pd.date_range(start, end - pd.Timedelta(days=1))
    look = pd.date_range(start, end + pd.Timedelta(days=H))
    ww = w.reindex(look)
    cc = cap.reindex(look)
    n = len(dates)
    et0_clim = doy_climatology(w["et0"], w.index.year < year)
    issue = dates - pd.Timedelta(days=1)
    tgt = np.array([[d + pd.Timedelta(days=k) for k in range(H)] for d in dates])
    if fsource == "perfect":
        f_rain = np.array([ww["rain"].reindex(r).to_numpy() for r in tgt])
        f_rs = np.array([ww["rs"].reindex(r).to_numpy() for r in tgt])
    else:
        if fsource == "clim":
            rain_c, rs_c = doy_climatology(w["rain"], w.index.year < year), doy_climatology(w["rs"], w.index.year < year)
            f_rain = np.array([rain_c[pd.DatetimeIndex(r).dayofyear - 1] for r in tgt])
            f_rs = np.array([rs_c[pd.DatetimeIndex(r).dayofyear - 1] for r in tgt])
        else:
            model = {"ml": "rf"}.get(fsource, fsource)
            f_rain = _fc_matrix("amt", model).reindex(issue).to_numpy()
            f_rs = _fc_matrix("rs", model).reindex(issue).to_numpy()
    f_et0 = np.array([et0_clim[pd.DatetimeIndex(r).dayofyear - 1] for r in tgt])
    vm = _vmax_map(p.pv, p.pump, year)
    f_vmax = vm.predict(np.nan_to_num(f_rs.ravel(), nan=float(np.nanmean(w["rs"])))).reshape(f_rs.shape) * kwp
    if np.isnan(f_rain).any():
        raise ValueError(f"missing forecasts for {season_name} {year}")
    ext = pd.date_range(start, end + pd.Timedelta(days=H + 40))
    edoy = ext.dayofyear - 1
    tr_mask = cap.index.year < year
    c_vmax = doy_climatology(cap["v_max"], tr_mask)[edoy]
    c_rain = doy_climatology(w["rain"], w.index.year < year)[edoy]
    return Inputs(dates=dates, rain=ww["rain"].to_numpy()[: n + H], et0=ww["et0"].to_numpy()[: n + H],
                  vmax=cc["v_max"].to_numpy()[: n + H], epump=cc["e_pump"].to_numpy()[: n + H],
                  epv=cc["e_pv"].to_numpy()[: n + H], f_rain=f_rain, f_vmax=f_vmax, f_et0=f_et0,
                  n_prep=SEASONS[season_name].prep_days, c_vmax=c_vmax, c_rain=c_rain, c_et0=et0_clim[edoy])


def design_kwp(p: Params, season_name: str = "Boro", window: int = 30, years=range(2001, TRAIN_END + 1)) -> dict:
    """Conventional sizing: peak 30-day mean gross demand (Kc*ET0 + SP, no rain credit) over training years,
    divided by mean daily DC yield in the same window, times hydraulic/electrical conversion."""
    w = weather()
    s = SEASONS[season_name]
    cap1 = _capacity_per_kwp(p.pv, p.pump)
    kc = kc_curve(s.field_days, p.paddy.kc, p.paddy.stage_frac)
    dem, yld = [], []
    for y in years:
        _, tp, end = season_dates(season_name, y)
        d = pd.date_range(tp, end - pd.Timedelta(days=1))
        dem.append(kc * w["et0"].reindex(d).to_numpy() + p.paddy.sp_ponded)
        yld.append(cap1["e_pv"].reindex(d).to_numpy())
    dem, yld = np.mean(dem, axis=0), np.mean(yld, axis=0)
    roll = pd.Series(dem).rolling(window).mean()
    k = int(roll.idxmax())
    d_net = float(roll.iloc[k])
    y_dc = float(pd.Series(yld).rolling(window).mean().iloc[k])
    v = d_net / 1000 * p.farm.area_m2 / p.farm.eta_conv
    e_h = float(hydraulic_energy_kwh(v, p.pump.tdh_m))
    e_el = e_h / (p.pump.eta_ww * p.pump.eta_ctrl)
    return {"season": season_name, "design_net_mm_d": d_net, "design_gross_m3_d": v, "hydraulic_kwh_d": e_h,
            "electric_kwh_d": e_el, "dc_yield_kwh_per_kwp_d": y_dc, "kwp": e_el / y_dc,
            "window_end_dat": k, "tdh_m": p.pump.tdh_m}


def run_batch(p: Params, strategies, seasons=("Aus", "Aman", "Boro"), years=range(2015, 2026),
              kwp: float | None = None, fsource: str = "ml", keep_traces: bool = False, extra: dict | None = None):
    kwp = kwp if kwp is not None else design_kwp(p)["kwp"]
    rows, traces = [], {}
    for sn in seasons:
        for y in years:
            inp = build_inputs(sn, y, p, kwp, fsource)
            for st in strategies:
                summ, tr = simulate(SEASONS[sn], inp, st, p)
                rows.append({"season": sn, "year": y, "strategy": st.name, "kwp": kwp, "fsource": fsource,
                             **(extra or {}), **summ, "n_log": len(st.log)})
                if keep_traces:
                    traces[(sn, y, st.name)] = (tr, list(st.log))
    return pd.DataFrame(rows), traces


def default_strategies():
    return [Strategy("CF"), Strategy("FI"), Strategy("AWD"), Strategy("AWD-R"), Strategy("SA-MPC"),
            Strategy("ORACLE", oracle=True)]
