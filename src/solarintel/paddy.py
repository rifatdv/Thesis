"""Daily bucket water balance for a bunded, puddled paddy field.

State S (mm): water storage relative to the saturated soil surface.
  S >= 0  : ponded water depth h = S.
  S <  0  : perched water table below the surface at depth d = -S / phi_d, phi_d = drainable porosity.
  S < S_ks: water table below the effective root zone -> soil-moisture stress (Ks < 1).

Daily update (all mm d-1):
  S' = S + P + I - Ks*Kc*ET0 - SP(S),   runoff = max(0, S' - bund),   S = min(S', bund)
SP(S) = sp_ponded when ponded, sp_ponded*sp_unponded_ratio otherwise.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import Params, Season


@dataclass
class Calendar:
    """Per-day agronomic schedule for one season (index 0 = transplanting day)."""
    kc: np.ndarray
    s_min: np.ndarray       # lowest acceptable storage (mm); -inf when irrigation not needed
    sensitive: np.ndarray   # bool, ponding required


def kc_curve(n: int, kc=(1.05, 1.20, 0.75), frac=(0.20, 0.25, 0.35, 0.20)) -> np.ndarray:
    """FAO-56 piecewise-linear Kc curve rescaled to n field days."""
    l1, l2, l3 = (np.cumsum(frac)[:3] * n).round().astype(int)
    d = np.arange(n)
    out = np.empty(n)
    out[d < l1] = kc[0]
    m = (d >= l1) & (d < l2)
    out[m] = kc[0] + (d[m] - l1) / max(l2 - l1, 1) * (kc[1] - kc[0])
    out[(d >= l2) & (d < l3)] = kc[1]
    m = d >= l3
    out[m] = kc[1] + (d[m] - l3) / max(n - 1 - l3, 1) * (kc[2] - kc[1])
    return out


def make_calendar(season: Season, p: Params) -> Calendar:
    n, pd_ = season.field_days, p.paddy
    phi = p.soil.drainable_porosity
    s_min = np.full(n, -phi * pd_.awd_depth_mm)
    sens = np.zeros(n, bool)
    sens[: pd_.sens_early_days] = True
    sens[n - pd_.flower_window[0]: n - pd_.flower_window[1]] = True
    s_min[sens] = 0.0
    s_min[n - pd_.final_drain_days:] = -np.inf
    return Calendar(kc_curve(n, pd_.kc, pd_.stage_frac), s_min, sens)


def storage_limits(p: Params) -> tuple[float, float]:
    """(S_ks, S_floor): stress onset (water table at root-zone bottom) and wilting floor."""
    phi = p.soil.drainable_porosity
    zr = p.paddy.root_zone_mm
    s_ks = -phi * zr
    s_floor = s_ks - (p.soil.theta_fc - p.soil.theta_wp) * zr
    return s_ks, s_floor


def ks_of(s: float, p: Params) -> float:
    s_ks, s_floor = storage_limits(p)
    if s >= s_ks:
        return 1.0
    return float(np.clip((s - s_floor) / (s_ks - s_floor), 0.0, 1.0))


def sp_of(s: float, p: Params) -> float:
    return p.paddy.sp_ponded if s >= 0 else p.paddy.sp_ponded * p.paddy.sp_unponded_ratio


def step(s: float, rain: float, irr: float, et0: float, kc: float, p: Params) -> dict:
    """Advance one day. Returns fluxes and the new state; closes the mass balance exactly."""
    ks = ks_of(s, p)
    etc = ks * kc * et0
    sp = sp_of(s, p)
    _, s_floor = storage_limits(p)
    s_new = s + rain + irr - etc - sp
    # Losses cannot drain storage below the wilting floor (ET and SP are curtailed proportionally).
    if s_new < s_floor:
        short = s_floor - s_new
        tot = etc + sp
        scale = max(0.0, (tot - short) / tot) if tot > 0 else 0.0
        etc, sp = etc * scale, sp * scale
        s_new = s + rain + irr - etc - sp
    runoff = max(0.0, s_new - p.paddy.bund_mm)
    s_new -= runoff
    return {"s": s_new, "etc": etc, "etc_pot": kc * et0, "sp": sp, "runoff": runoff, "ks": ks}


def initial_storage(season: Season, p: Params) -> float:
    """Storage at the start of land preparation: unsaturated puddle layer (negative mm)."""
    th = p.soil.theta_fc if season.theta0 == "fc" else 0.5 * (p.soil.theta_fc + p.soil.theta_wp)
    return -(p.soil.porosity - th) * p.paddy.puddle_depth_mm
