"""Solar pumping system sizing (training years only).

Design daily volume V_d (m3/d, gross) = peak 15-day mean of the crop's net requirement Kc*ET0 + SP divided by
eta_app [no rainfall credit; conventional crop-based design]. Land preparation is evaluated separately as the number
of days the sized system needs to deliver the land-preparation volume.
Analytical (conventional) design:  P_pv = E_hyd / (eta_sub * PSH * PR),  E_hyd = rho g H V_d / 3.6e6
Simulation-based design: smallest whole number of modules N such that the hourly PV-pump simulation delivers
7 x V_d over 7 consecutive days in >= `reliability` of the 7-day windows ending on design-season days of the training
years (the paddy storage buffers day-to-day variability). The pump is matched to the array:
rated electrical input = pump_ratio * N * P_module, BEP flow from the hydraulic identity at the design head.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .pump import G, RHO, Pump

PR_CONVENTIONAL = 0.75   # performance ratio assumed by the analytical method (assumption)


def pump_for_array(n_modules: int, module_w: float, head_static_m: float, friction_m: float,
                   eta_max: float, pump_ratio: float = 0.9, start_scale: float = 1.0) -> Pump:
    p_rated = pump_ratio * n_modules * module_w
    h_bep = head_static_m + friction_m
    eta_tot = eta_max * 0.88 * 0.96
    q_bep = eta_tot * p_rated / (RHO * G * h_bep) * 3600.0
    return Pump(q_bep_m3h=q_bep, h_static_m=head_static_m, friction_m_at_bep=friction_m, eta_max=eta_max,
                start_scale=start_scale)


def daily_capacity(p_module_w: pd.Series, n_modules: int, pump: Pump, tz: str = "Asia/Dhaka"):
    """Hourly -> local-day capacity (m3/d), energy used at full capacity (kWh/d), PV energy (kWh/d),
    and the (days, 24) hourly flow and power matrices."""
    p_dc = p_module_w.to_numpy() * n_modules
    q, pin = pump.flow_from_power(p_dc)
    idx = p_module_w.index.tz_convert(tz)
    df = pd.DataFrame({"q": q, "pin": pin, "pv": p_dc}, index=idx)
    df["day"] = idx.tz_localize(None).normalize()
    df["hour"] = idx.hour
    cap = df.groupby("day").q.sum()
    e = df.groupby("day").pin.sum() / 1000.0
    pv = df.groupby("day").pv.sum() / 1000.0
    qh = df.pivot_table(index="day", columns="hour", values="q", aggfunc="sum").reindex(columns=range(24), fill_value=0).fillna(0)
    ph = df.pivot_table(index="day", columns="hour", values="pin", aggfunc="sum").reindex(columns=range(24), fill_value=0).fillna(0)
    return cap, e, pv, qh, ph


@dataclass
class SizingResult:
    v_design_m3d: float
    v_crop_m3d: float
    v_prep_m3d: float
    n_modules: int
    kwp: float
    pump_kw: float
    pump_hp: float
    q_bep_m3h: float
    reliability: float
    analytic_kwp: float
    analytic_modules: int
    e_hyd_kwh_d: float
    psh: float


def size_system(v_design: float, v_crop: float, v_prep: float, p_module_w: pd.Series, poa_kwh_d: pd.Series,
                design_days: pd.DatetimeIndex, head_static_m: float, friction_m: float, eta_max: float,
                module_w: float, reliability: float = 0.90, n_max: int = 400,
                demand_m3d: pd.Series | None = None) -> SizingResult:
    """demand_m3d: daily gross crop requirement on the design days (time-varying). If given, the reliability test
    compares each 7-day capacity with the 7-day requirement of the same window (D-2A-008); otherwise with 7*V_d."""
    h = head_static_m + friction_m
    dem7 = demand_m3d.rolling(7, min_periods=7).sum().reindex(design_days) if demand_m3d is not None else None
    e_hyd = RHO * G * h * v_design / 3.6e6
    psh = float(poa_kwh_d.reindex(design_days).mean())
    eta_sub = eta_max * 0.88 * 0.96
    p_an = e_hyd / (eta_sub * psh * PR_CONVENTIONAL)          # kWp
    n_an = int(np.ceil(p_an * 1000 / module_w))
    lo, hi = 1, n_max
    best = None
    while lo <= hi:                                           # capacity is monotone in N -> bisection
        mid = (lo + hi) // 2
        pump = pump_for_array(mid, module_w, head_static_m, friction_m, eta_max)
        cap = daily_capacity(p_module_w, mid, pump)[0]
        cap7 = cap.rolling(7).sum().reindex(design_days)      # paddy storage buffers day-to-day variability
        if dem7 is not None:
            ok = dem7.notna()
            rel = float((cap7[ok] >= dem7[ok]).mean())
        else:
            rel = float((cap7 >= 7 * v_design).mean())
        if rel >= reliability:
            best, hi = (mid, pump, rel), mid - 1
        else:
            lo = mid + 1
    if best is None:
        raise ValueError("no feasible array within n_max")
    n, pump, rel = best
    return SizingResult(v_design, v_crop, v_prep, n, n * module_w / 1000, pump.p_rated_w / 1000, pump.p_rated_w / 745.7,
                        pump.q_bep_m3h, rel, p_an, n_an, e_hyd, psh)
