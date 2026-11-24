"""Season simulator, baseline irrigation strategies and performance metrics.

All strategies share: field (1 ha reference), soil, PV array, pump, groundwater budget, initial soil moisture,
land-preparation rule and physics. A strategy returns a desired gross pumped volume for the day (m3); the
simulator delivers min(desired, PV-limited capacity of the day, remaining groundwater budget).
Operating hours and energy are computed from the day's hourly flow profile, running the pump in the
highest-flow hours first until the delivered volume is reached.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .paddy import SoilParams, step, w_at_level, water_level_mm


# ------------------------------------------------------------------ crop calendar
@dataclass(frozen=True)
class Season:
    name: str
    transplant_mmdd: str
    field_days: int
    prep_days: int
    variety: str
    kc: tuple = (1.05, 1.20, 0.75)           # FAO-56 Table 12 (rice): ini, mid, end (end within 0.90-0.60)
    stage_frac: tuple = (0.20, 0.25, 0.35, 0.20)  # FAO-56 Table 11 rice lengths (30/30/60/30) rescaled
    ponded_early_days: int = 14              # keep shallow ponding after transplanting (establishment)
    flower_window: tuple = (40, 20)          # keep ponded from (dur-40) to (dur-20) days after transplanting
    final_drain_days: int = 14               # no irrigation before harvest


def kc_curve(s: Season) -> np.ndarray:
    n = s.field_days
    l1, l2, l3 = (np.cumsum(s.stage_frac)[:3] * n).round().astype(int)
    d = np.arange(n, dtype=float)
    k = np.full(n, s.kc[0])
    m = (d >= l1) & (d < l2)
    k[m] = s.kc[0] + (d[m] - l1) / max(l2 - l1, 1) * (s.kc[1] - s.kc[0])
    k[(d >= l2) & (d < l3)] = s.kc[1]
    m = d >= l3
    k[m] = s.kc[1] + (d[m] - l3) / max(n - 1 - l3, 1) * (s.kc[2] - s.kc[1])
    return k


def stage_min_level(s: Season, awd_mm: float = 150.0) -> np.ndarray:
    """Lowest acceptable field-tube water level (mm) per day after transplanting."""
    n = s.field_days
    lv = np.full(n, -awd_mm)
    lv[: s.ponded_early_days] = 0.0
    lv[n - s.flower_window[0]: n - s.flower_window[1]] = 0.0
    lv[n - s.final_drain_days:] = -np.inf
    return lv


# ------------------------------------------------------------------ inputs for one season-site
@dataclass
class SeasonInputs:
    dates: pd.DatetimeIndex          # prep start .. harvest-1 (+ H lookahead rows in arrays)
    n_prep: int
    rain: np.ndarray                 # mm/d (reference rainfall)
    et0: np.ndarray                  # mm/d
    cap_m3: np.ndarray               # PV-limited max deliverable volume (m3/d)
    hourly_q: np.ndarray             # (days, 24) m3/h at full available power
    hourly_p: np.ndarray             # (days, 24) W drawn at that flow
    pv_kwh: np.ndarray               # PV DC energy available (kWh/d)
    w0: float                        # initial root-zone storage (mm) at prep start
    fc: dict = field(default_factory=dict)  # forecasts: arrays (n, H) keyed 'rain', 'cap', 'p_wet', ...
    area_m2: float = 10_000.0
    eta_app: float = 0.80            # conveyance + application efficiency (scenario)
    budget_m3: float = np.inf        # seasonal groundwater withdrawal budget


@dataclass
class Strategy:
    name: str
    params: dict = field(default_factory=dict)
    state: dict = field(default_factory=dict)
    log: list = field(default_factory=list)

    def reset(self):
        self.state, self.log = {}, []


def gross_m3(net_mm: float, inp: SeasonInputs) -> float:
    return max(0.0, net_mm) / 1000.0 * inp.area_m2 / inp.eta_app


def net_mm(v_m3: float, inp: SeasonInputs) -> float:
    return v_m3 * 1000.0 / inp.area_m2 * inp.eta_app


TARGET_MM = 50.0


def _need_to_target(h, w, soil: SoilParams, target=TARGET_MM):
    return max(0.0, soil.w_sat - w) + max(0.0, target - h)


def rule_decision(st: Strategy, i: int, j: int, h: float, w: float, kc: np.ndarray, lv: np.ndarray,
                  inp: SeasonInputs, soil: SoilParams) -> float:
    """Baselines. i: index in arrays; j: day after transplanting."""
    if not np.isfinite(lv[j]):
        st.state["refill"] = False
        return 0.0
    level = water_level_mm(h, w, soil)
    loss = kc[j] * float(inp.fc["et0"][i, 0]) + soil.sp_mm_d  # expected loss today (climatological ET0)
    refill = st.state.get("refill", False)
    if st.name == "FIXED":
        if j % st.params.get("interval", 4) == 0 and level < TARGET_MM - 5:
            refill = True
    elif st.name in ("AWD", "RAIN-AWARE"):
        trig = lv[j] + st.params.get("margin", 10.0) if lv[j] < 0 else 20.0
        if not refill and level <= trig:
            refill = True
            if st.name == "RAIN-AWARE":
                exp = st.params.get("lam", 0.7) * float(np.sum(inp.fc["rain"][i, :2]))
                st.state["target"] = max(TARGET_MM - exp, 10.0)
                # skip if expected rain alone keeps the level above the stage minimum for 2 days
                if lv[j] < 0 and level - 2 * loss / soil.phi_d + exp / soil.phi_d > lv[j] + 10:
                    refill = False
                    st.log.append((str(inp.dates[i].date()), "SKIP_RAIN", round(exp, 1)))
            else:
                st.state["target"] = TARGET_MM
    tgt = st.state.get("target", TARGET_MM) if st.name != "FIXED" else TARGET_MM
    if refill and level >= tgt - 5:
        refill = False
    st.state["refill"] = refill
    if not refill:
        return 0.0
    return gross_m3(_need_to_target(h, w, soil, tgt) + loss, inp)


def hours_and_energy(v: float, q_h: np.ndarray, p_h: np.ndarray) -> tuple[float, float]:
    """Run highest-flow hours first until v (m3) is delivered; returns (hours, kWh)."""
    if v <= 0:
        return 0.0, 0.0
    order = np.argsort(-q_h)
    rem, hrs, e = v, 0.0, 0.0
    for k in order:
        if q_h[k] <= 0 or rem <= 1e-9:
            break
        frac = min(1.0, rem / q_h[k])
        hrs += frac
        e += frac * p_h[k] / 1000.0
        rem -= frac * q_h[k]
    return hrs, e


def simulate(season: Season, inp: SeasonInputs, st: Strategy, soil: SoilParams, decide) -> tuple[dict, pd.DataFrame]:
    """decide(st, i, j, h, w, kc, lv, inp, soil, budget_left) -> desired m3 (only for field days)."""
    st.reset()
    kc, lv = kc_curve(season), stage_min_level(season)
    h, w = 0.0, inp.w0
    budget = inp.budget_m3
    rows = []
    n = inp.n_prep + season.field_days
    for i in range(n):
        j = i - inp.n_prep
        if j < 0:   # land preparation (identical for all strategies): saturate and pond to target
            desired = gross_m3(_need_to_target(h, w, soil) + 1.05 * inp.et0[i] + soil.sp_mm_d, inp)
            k_today = 1.05 if h > 0 else 0.0
        else:
            desired = decide(st, i, j, h, w, kc, lv, inp, soil, budget)
            k_today = kc[j]
        v = max(0.0, min(desired, inp.cap_m3[i], budget))
        budget -= v
        hrs, e = hours_and_energy(v, inp.hourly_q[i], inp.hourly_p[i])
        r = step(h, w, inp.rain[i], net_mm(v, inp), inp.et0[i], k_today, soil)
        rows.append({"date": inp.dates[i], "dat": j, "phase": "prep" if j < 0 else "field", "level0": water_level_mm(h, w, soil),
                     "rain": inp.rain[i], "et0": inp.et0[i], "kc": k_today, "desired_m3": desired, "pumped_m3": v,
                     "cap_m3": inp.cap_m3[i], "pump_h": hrs, "energy_kwh": e, "pv_kwh": inp.pv_kwh[i],
                     "min_level": lv[j] if j >= 0 else -np.inf, **r})
        h, w = r["h"], r["w"]
    return metrics(pd.DataFrame(rows).set_index("date"), inp), pd.DataFrame(rows).set_index("date")


def metrics(tr: pd.DataFrame, inp: SeasonInputs) -> dict:
    f = tr[tr.phase == "field"]
    viol = (f["level"] < f["min_level"] - 1e-6) & np.isfinite(f["min_level"])
    req = f["desired_m3"] > 0.5
    full = (f["pumped_m3"] >= f["desired_m3"] - 0.5) | ~req
    out = {
        "pumped_m3": tr.pumped_m3.sum(), "pumped_field_m3": f.pumped_m3.sum(),
        "pumped_prep_m3": tr.loc[tr.phase == "prep", "pumped_m3"].sum(),
        "irrig_net_mm": net_mm(tr.pumped_m3.sum(), inp),
        "rain_mm": f.rain.sum(), "eff_rain_mm": float((f.rain - f.runoff).clip(lower=0).sum()),
        "etc_mm": f.etc.sum(), "eta_mm": f.eta.sum(), "unmet_demand_mm": float((f.etc - f.eta).sum()),
        "stress_days": int((f.ks < 1 - 1e-9).sum()), "viol_days": int(viol.sum()),
        "perc_mm": f.perc.sum(), "runoff_mm": f.runoff.sum(),
        "pump_hours": tr.pump_h.sum(), "energy_kwh": tr.energy_kwh.sum(), "pv_kwh": tr.pv_kwh.sum(),
        "pump_days": int((tr.pumped_m3 > 0.5).sum()),
        "reliability": float(full[req].mean()) if req.any() else 1.0,
        "capacity_m3": tr.cap_m3.sum(), "balance_err_max": float(tr.balance_err.abs().max()),
        "capacity_violation_m3": float((tr.pumped_m3 - tr.cap_m3).clip(lower=0).sum()),
    }
    out["solar_util"] = out["energy_kwh"] / out["pv_kwh"] if out["pv_kwh"] > 0 else np.nan
    out["kwh_per_m3"] = out["energy_kwh"] / out["pumped_m3"] if out["pumped_m3"] > 0 else np.nan
    return out
