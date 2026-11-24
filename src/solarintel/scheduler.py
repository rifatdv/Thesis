"""Irrigation strategies and the season simulator.

All strategies return a *desired* gross pumped volume for the current day (m3). The simulator then
delivers min(desired, actual PV-limited pumpable volume of that day) -- the same physical constraint for
every strategy. Strategies may only use information available at the start of day d: state S at the
start of the day, observations up to d-1 and forecasts issued at the end of day d-1.

Proposed SA-MPC (solar-aware model predictive control), solved each day as an LP over H days:
    min  sum_k [ w_v * g_k + w_u(k) * u_k + w_o * o_k ]
    s.t. S_k = S_{k-1} + c v_k + lam*Rhat_k - Kc_k*ET0hat_k - SP_k - o_k       (water balance)
         S_{k-1} + c v_k <= S_target                                          (no over-filling by irrigation)
         S_k <= bund ;  S_k + u_k >= s_min_k + margin                          (bund, soft stress threshold)
         0 <= v_k <= beta * Vhat_k ;  sum_k v_k <= cap_remaining               (PV energy, withdrawal cap)
         u_k, o_k >= 0
with c = 1000*eta_conv/A (mm per m3), g_k = 1000 v_k / A (gross mm).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from .config import Params, Season
from .paddy import Calendar, make_calendar, initial_storage, sp_of, step, storage_limits


@dataclass
class Inputs:
    """Season inputs aligned on dates from prep start to harvest-1 (+ H days of lookahead)."""
    dates: pd.DatetimeIndex
    rain: np.ndarray
    et0: np.ndarray
    vmax: np.ndarray          # actual PV-limited pumpable volume (m3/d)
    epump: np.ndarray         # pump electrical energy if run all day (kWh/d)
    epv: np.ndarray           # PV DC energy available (kWh/d)
    # forecasts issued at end of day d-1 for day d+k-1, shape (n, H): lead k = 1..H
    f_rain: np.ndarray
    f_vmax: np.ndarray
    f_et0: np.ndarray
    n_prep: int
    # climatology (training years) aligned on dates, extended beyond the season for the terminal buffer
    c_vmax: np.ndarray | None = None
    c_rain: np.ndarray | None = None
    c_et0: np.ndarray | None = None


@dataclass
class MPCConfig:
    horizon: int = 7
    lam: float = 0.5          # weight on forecast rainfall
    beta: float = 0.9         # derating of forecast pumpable volume
    margin: float = 10.0      # mm above stage minimum
    w_v: float = 1.0
    w_u: float = 20.0
    w_u_sens: float = 40.0
    w_o: float = 0.5
    opportunistic: bool = True  # pump at full actual capacity when an energy-limited deficit is projected
    buffer: bool = True         # terminal storage buffer from post-horizon climatological energy deficit
    buffer_days: int = 30


@dataclass
class RuleConfig:
    target: float = 50.0
    cf_low: float = 20.0
    fi_interval: int = 5
    awd_margin: float = 10.0
    awdr_lam: float = 0.5


@dataclass
class Strategy:
    name: str
    mpc: MPCConfig = field(default_factory=MPCConfig)
    rule: RuleConfig = field(default_factory=RuleConfig)
    oracle: bool = False
    _refill: bool = False
    _target: float = 50.0
    log: list = field(default_factory=list)

    def reset(self):
        self._refill = False
        self._target = self.rule.target
        self.log = []


def _gross_m3(net_mm: float, p: Params) -> float:
    return max(0.0, net_mm) / 1000.0 * p.farm.area_m2 / p.farm.eta_conv


def _rule_decision(st: Strategy, i: int, s: float, cal: Calendar, inp: Inputs, p: Params) -> float:
    r = st.rule
    j = i - inp.n_prep  # day after transplanting
    s_min = cal.s_min[j]
    if not np.isfinite(s_min):
        st._refill = False
        return 0.0
    loss_est = cal.kc[j] * inp.f_et0[i, 0] + sp_of(s, p)
    start = False
    if not st._refill:
        if st.name == "CF":
            start = s < r.cf_low
        elif st.name == "FI":
            start = j % r.fi_interval == 0 and s < r.target - 5.0
        elif st.name in ("AWD", "AWD-R"):
            start = s <= s_min + r.awd_margin
        if start:
            st._refill, st._target = True, r.target
            if st.name == "AWD-R":
                # rainfall-aware: lower this event's refill target by the weighted 2-day rain forecast,
                # but never below the level needed to stay above the threshold today.
                e2 = r.awdr_lam * (inp.f_rain[i, 0] + inp.f_rain[i, 1])
                floor = s_min + r.awd_margin + 5.0
                st._target = max(r.target - e2, floor)
                if s - loss_est + inp.f_rain[i, 0] * r.awdr_lam >= s_min + r.awd_margin and e2 >= r.target - s:
                    st._refill = False  # forecast rain expected to cover the refill: skip
    if st._refill and s >= st._target - 5.0:
        st._refill = False
    if not st._refill:
        return 0.0
    return _gross_m3(st._target - s + loss_est, p)


def _mpc_decision(st: Strategy, i: int, s: float, cal: Calendar, inp: Inputs, p: Params,
                  cap_left: float) -> float:
    m = st.mpc
    H = m.horizon
    n_field = len(cal.kc)
    j0 = i - inp.n_prep
    if not np.isfinite(cal.s_min[j0]):
        return 0.0
    idx = np.clip(np.arange(j0, j0 + H), 0, n_field - 1)
    kc, smin = cal.kc[idx], cal.s_min[idx]
    sens = cal.sensitive[idx]
    if st.oracle:
        rain = inp.rain[i:i + H]
        et0 = inp.et0[i:i + H]
        vhat = inp.vmax[i:i + H]
        lam, beta = 1.0, 1.0
    else:
        rain, et0, vhat = inp.f_rain[i, :H], inp.f_et0[i, :H], inp.f_vmax[i, :H]
        lam, beta = m.lam, m.beta
    H = len(rain)
    kc, smin, sens = kc[:H], smin[:H], sens[:H]
    c = 1000.0 * p.farm.eta_conv / p.farm.area_m2
    g = 1000.0 / p.farm.area_m2
    req = np.where(np.isfinite(smin), smin + m.margin, -1e9)
    sp = np.array([sp_of(x, p) for x in np.where(np.isfinite(smin), req, -1.0)])
    rhs_flux = lam * rain - kc * et0 - sp
    # variables: v(0..H-1), S(H..2H-1), u(2H..3H-1), o(3H..4H-1)
    nv = 4 * H
    cost = np.zeros(nv)
    cost[:H] = m.w_v * g
    cost[2 * H:3 * H] = np.where(sens, m.w_u_sens, m.w_u) * np.isfinite(smin)
    cost[3 * H:] = m.w_o
    A_eq = np.zeros((H, nv)); b_eq = np.zeros(H)
    A_ub, b_ub = [], []
    for k in range(H):
        A_eq[k, H + k] = 1.0; A_eq[k, k] = -c; A_eq[k, 3 * H + k] = 1.0
        if k > 0:
            A_eq[k, H + k - 1] = -1.0
            b_eq[k] = rhs_flux[k]
        else:
            b_eq[k] = s + rhs_flux[k]
        row = np.zeros(nv); row[k] = c          # S_{k-1} + c v_k <= target
        if k > 0:
            row[H + k - 1] = 1.0; A_ub.append(row); b_ub.append(st.rule.target)
        else:
            A_ub.append(row); b_ub.append(max(st.rule.target - s, 0.0))
        if np.isfinite(smin[k]):                # -S_k - u_k <= -req_k
            row = np.zeros(nv); row[H + k] = -1.0; row[2 * H + k] = -1.0
            A_ub.append(row); b_ub.append(-req[k])
    b_req = _terminal_buffer(st, i, j0 + H, cal, inp, p) if (m.buffer and inp.c_vmax is not None) else 0.0
    if b_req > 0 and np.isfinite(smin[H - 1]):
        # soft terminal constraint: S_{H-1} + u_{H-1} >= req_{H-1} + buffer
        A_ub[-1][:] = 0.0
        A_ub[-1][H + H - 1] = -1.0; A_ub[-1][2 * H + H - 1] = -1.0
        b_ub[-1] = -min(req[H - 1] + b_req, st.rule.target)
    if cap_left is not None and np.isfinite(cap_left):
        row = np.zeros(nv); row[:H] = 1.0; A_ub.append(row); b_ub.append(max(cap_left, 0.0))
    _, s_floor = storage_limits(p)
    bounds = ([(0.0, max(beta * v, 0.0)) for v in vhat] + [(s_floor - 500, p.paddy.bund_mm)] * H
              + [(0.0, None if np.isfinite(x) else 0.0) for x in smin] + [(0.0, None)] * H)
    res = linprog(cost, A_ub=np.array(A_ub), b_ub=np.array(b_ub), A_eq=A_eq, b_eq=b_eq,
                  bounds=bounds, method="highs")
    if res.status != 0:
        st.log.append((str(inp.dates[i].date()), "LP_FAIL", res.message))
        return _rule_decision(Strategy("AWD"), i, s, cal, inp, p)
    v, u = res.x[:H], res.x[2 * H:3 * H]
    if u.max() > 0.5:
        limited = bool(np.any(v >= beta * vhat - 1e-6))
        if u[: min(3, H)].max() > 0.5:
            st.log.append((str(inp.dates[i].date()), "PLANNED_DEFICIT",
                           f"{u[:3].max():.1f} mm below threshold within 3 d; "
                           + ("energy/capacity-limited" if limited else "target/other-limited")))
        if limited and m.opportunistic:
            # A deficit is projected because forecast energy is short: use all of today's actual sunshine
            # (the simulator caps at the real PV-limited volume), never filling above the refill target.
            return _gross_m3(st.rule.target - s + kc[0] * et0[0] + sp_of(s, p), p)
    return float(v[0])


def _terminal_buffer(st: Strategy, i: int, j_end: int, cal: Calendar, inp: Inputs, p: Params) -> float:
    """Storage (mm) needed at the end of the horizon so that the climatological balance of demand
    (Kc*ET0 + SP + threshold step-ups) against PV-limited supply over the next `buffer_days` never drives
    storage below the stage minimum: max cumulative deficit (sequent-peak principle)."""
    m = st.mpc
    n_field = len(cal.kc)
    c = 1000.0 * p.farm.eta_conv / p.farm.area_m2
    cum, worst = 0.0, 0.0
    for d in range(m.buffer_days):
        j = j_end + d
        if j >= n_field or not np.isfinite(cal.s_min[j]):
            break
        ii = i + m.horizon + d
        if ii >= len(inp.c_vmax):
            break
        step_up = max(0.0, cal.s_min[j] - cal.s_min[j - 1]) if j > 0 and np.isfinite(cal.s_min[j - 1]) else 0.0
        demand = cal.kc[j] * inp.c_et0[ii] + sp_of(cal.s_min[j] + m.margin, p) + step_up
        supply = m.beta * c * inp.c_vmax[ii] + m.lam * inp.c_rain[ii]
        cum += demand - supply
        worst = max(worst, cum)
    return worst


def simulate(season: Season, inp: Inputs, st: Strategy, p: Params) -> tuple[dict, pd.DataFrame]:
    cal = make_calendar(season, p)
    st.reset()
    s = initial_storage(season, p)
    cap_left = p.farm.seasonal_cap_m3 if p.farm.seasonal_cap_m3 is not None else np.inf
    n_tot = inp.n_prep + season.field_days
    rows = []
    for i in range(n_tot):
        j = i - inp.n_prep
        if j < 0:  # land preparation: identical for all strategies, pump to target as fast as possible
            desired = _gross_m3(st.rule.target - s + inp.et0[i] * 1.05 + p.paddy.sp_ponded, p)
            kc = 1.05 if s >= 0 else 0.0
        else:
            kc = cal.kc[j]
            if st.name in ("SA-MPC", "ORACLE"):
                desired = _mpc_decision(st, i, s, cal, inp, p, cap_left)
            else:
                desired = _rule_decision(st, i, s, cal, inp, p)
        v = min(desired, inp.vmax[i], cap_left)
        v = max(v, 0.0)
        cap_left -= v
        irr = v * 1000.0 / p.farm.area_m2 * p.farm.eta_conv
        e = inp.epump[i] * (v / inp.vmax[i]) if inp.vmax[i] > 0 else 0.0
        r = step(s, inp.rain[i], irr, inp.et0[i], kc, p)
        s_min = cal.s_min[j] if j >= 0 else -np.inf
        rows.append({"date": inp.dates[i], "phase": "prep" if j < 0 else "field", "dat": j,
                     "s0": s, "rain": inp.rain[i], "et0": inp.et0[i], "kc": kc, "desired_m3": desired,
                     "pumped_m3": v, "irr_net_mm": irr, "energy_kwh": e, "epv_kwh": inp.epv[i],
                     "vmax_m3": inp.vmax[i], "s_min": s_min, "unmet_m3": max(0.0, desired - v), **r})
        s = r["s"]
    tr = pd.DataFrame(rows).set_index("date")
    return summarize(tr, p), tr


def summarize(tr: pd.DataFrame, p: Params) -> dict:
    f = tr[tr.phase == "field"]
    A = p.farm.area_m2
    viol = f["s"] < f["s_min"] - 1e-6
    deficit = (f["s_min"] - f["s"]).clip(lower=0).where(np.isfinite(f["s_min"]), 0.0)
    out = {
        "pumped_m3": tr["pumped_m3"].sum(),
        "pumped_field_m3": f["pumped_m3"].sum(),
        "pumped_prep_m3": tr.loc[tr.phase == "prep", "pumped_m3"].sum(),
        "pumped_mm": tr["pumped_m3"].sum() / A * 1000,
        "energy_kwh": tr["energy_kwh"].sum(),
        "epv_kwh": tr["epv_kwh"].sum(),
        "rain_mm": f["rain"].sum(),
        "etc_mm": f["etc"].sum(),
        "etc_pot_mm": f["etc_pot"].sum(),
        "et_deficit_mm": (f["etc_pot"] - f["etc"]).sum(),
        "sp_mm": f["sp"].sum(),
        "runoff_mm": f["runoff"].sum(),
        "viol_days": int(viol.sum()),
        "deficit_mmd": float(deficit.sum()),
        "pump_days": int((tr["pumped_m3"] > 0.01).sum()),
        "unmet_m3": tr["unmet_m3"].sum(),
        "s_end_prep": float(tr.loc[tr.phase == "prep", "s"].iloc[-1]) if (tr.phase == "prep").any() else np.nan,
    }
    out["solar_util"] = out["energy_kwh"] / out["epv_kwh"] if out["epv_kwh"] > 0 else np.nan
    out["energy_violation_m3"] = float((tr["pumped_m3"] - tr["vmax_m3"]).clip(lower=0).sum())
    return out
