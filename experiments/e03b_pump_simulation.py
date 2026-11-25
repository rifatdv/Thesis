"""Stage 6b: water-pump simulation of the sized PV-pump systems (models/system_design.json), all days 2015-2025.
Uses the verified modules only (pump.Pump, sizing.pump_for_array/daily_capacity, harness.pv_module).
Outputs (results/tables): e03b_pump_curves.csv, e03b_min_operating_power.csv, e03b_daily_operation.csv,
e03b_operation_summary.csv, e03b_head_feasibility.csv. No physical pump was tested; all values are simulated."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel import config as C  # noqa: E402
from solarintel.acquire import SITES  # noqa: E402
from solarintel.harness import pv_module  # noqa: E402
from solarintel.pump import G, RHO  # noqa: E402
from solarintel.sizing import daily_capacity, pump_for_array  # noqa: E402

T = ROOT / "results" / "tables"
design = json.load(open(ROOT / "models" / "system_design.json"))
HEADS = [6.0, 12.0, 18.0, 25.0]
curves, minp, daily, feas = [], [], [], []
for s in SITES:
    d = design[s]
    pump = pump_for_array(d["n_modules"], C.MODULE_W, d["head_static_m"], C.FRICTION_M, C.ETA_PUMP_MAX)
    for gw in HEADS:
        hs = gw + C.DRAWDOWN_M
        p, q, h, n = pump.curve(hs)
        ok = q.max() > 0
        if ok:
            eta = pump.eta_p(q, n) * pump.eta_motor * pump.eta_vfd
            curves.append(pd.DataFrame({"site": s, "gw_depth_m": gw, "h_static_m": hs, "p_in_w": p, "q_m3h": q, "head_m": h,
                                        "speed_ratio": n, "p_hyd_w": RHO * G * q / 3600 * h, "wire_to_water_eff": eta}))
        start = float(p[np.argmax(q > 0)]) if ok else np.nan
        minp.append({"site": s, "gw_depth_m": gw, "h_static_m": hs, "shutoff_head_m": pump.h0, "feasible": bool(ok and hs < pump.h0),
                     "min_operating_power_w": start, "rated_power_w": pump.p_rated_w, "q_at_rated_m3h": float(q.max()) if ok else 0.0,
                     "array_dc_kwp": d["kwp"], "min_power_share_of_array": start / (d["kwp"] * 1000) if ok else np.nan})
    # daily operation at the design head over all days (simulated)
    pm = pv_module(s)["p_module_w"]
    cap, e, pv, qh, ph = daily_capacity(pm, d["n_modules"], pump)
    hours = (qh > 0).sum(axis=1)
    dd = pd.DataFrame({"site": s, "date": cap.index, "volume_m3": cap.values, "pump_energy_kwh": e.values, "pv_energy_kwh": pv.values,
                       "operating_hours": hours.values})
    dd["specific_energy_kwh_m3"] = (dd.pump_energy_kwh / dd.volume_m3).where(dd.volume_m3 > 0)
    dd["pv_utilisation"] = (dd.pump_energy_kwh / dd.pv_energy_kwh).where(dd.pv_energy_kwh > 0)
    dd["no_flow_day"] = dd.volume_m3 <= 0
    dd = dd[(dd.date >= "2015-01-01") & (dd.date <= "2025-12-31")]
    daily.append(dd)
    # energy balance check: electrical energy drawn never exceeds PV DC energy
    feas.append({"site": s, "days": len(dd), "max_draw_minus_pv_kwh": float((dd.pump_energy_kwh - dd.pv_energy_kwh).max()),
                 "energy_conservation_ok": bool((dd.pump_energy_kwh <= dd.pv_energy_kwh + 1e-9).all()),
                 "no_flow_days": int(dd.no_flow_day.sum())})
curves = pd.concat(curves, ignore_index=True); daily = pd.concat(daily, ignore_index=True)
daily["month"] = pd.to_datetime(daily.date).dt.month
summ = daily.groupby(["site", "month"]).agg(volume_m3_mean=("volume_m3", "mean"), volume_m3_p10=("volume_m3", lambda x: x.quantile(0.1)),
                                            operating_hours_mean=("operating_hours", "mean"), specific_energy_kwh_m3=("specific_energy_kwh_m3", "median"),
                                            pv_utilisation=("pv_utilisation", "median"), no_flow_days=("no_flow_day", "sum")).reset_index()
curves.to_csv(T / "e03b_pump_curves.csv", index=False)
pd.DataFrame(minp).to_csv(T / "e03b_min_operating_power.csv", index=False)
daily.drop(columns="month").to_csv(T / "e03b_daily_operation.csv", index=False)
summ.to_csv(T / "e03b_operation_summary.csv", index=False)
pd.DataFrame(feas).to_csv(T / "e03b_head_feasibility.csv", index=False)
print(pd.DataFrame(minp).round(2).to_string(index=False)); print(pd.DataFrame(feas).to_string(index=False))
