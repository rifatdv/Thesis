"""Hourly PV array output (pvlib) and a direct-coupled solar water pump model.

PV chain: GHI (NASA POWER, hourly UTC) -> Erbs decomposition -> Perez transposition (tilt, azimuth)
-> Faiman module temperature -> PVWatts DC power with fixed DC derate.
Pump: P_in = min(eta_ctrl*P_dc, P_rated) if eta_ctrl*P_dc >= min_load*P_rated else 0;
      Q = eta_ww * P_in / (rho g TDH)   [m3 s-1]
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
import pvlib

from .config import G, LAT, LON, ELEV_M, RHO_W, Params, PVSystem, Pump
from .weather import power_hourly_utc


@lru_cache(maxsize=4)
def pv_per_kwp(pv: PVSystem = PVSystem()) -> pd.DataFrame:
    """Hourly DC power per kWp installed (W/kWp) and POA irradiance (W m-2), UTC index."""
    h = power_hourly_utc().copy()
    ghi = h["ghi"].clip(lower=0).fillna(0.0)
    t_mid = h.index + pd.Timedelta(minutes=30)
    sp = pvlib.solarposition.get_solarposition(t_mid, LAT, LON, altitude=ELEV_M)
    sp.index = h.index
    dni_extra = pvlib.irradiance.get_extra_radiation(t_mid)
    dni_extra = pd.Series(np.asarray(dni_extra), index=h.index)
    erbs = pvlib.irradiance.erbs(ghi, sp["zenith"], t_mid.dayofyear)
    am = pvlib.atmosphere.get_relative_airmass(sp["apparent_zenith"])
    poa = pvlib.irradiance.get_total_irradiance(
        pv.tilt, pv.azimuth, sp["apparent_zenith"], sp["azimuth"],
        dni=erbs["dni"], ghi=ghi, dhi=erbs["dhi"], dni_extra=dni_extra, airmass=am,
        albedo=pv.albedo, model="perez")
    poa_g = poa["poa_global"].clip(lower=0).fillna(0.0)
    tcell = pvlib.temperature.faiman(poa_g, h["tair"].fillna(h["tair"].mean()), h["wind"].fillna(1.0))
    pdc = pvlib.pvsystem.pvwatts_dc(poa_g, tcell, 1000.0, pv.gamma_pdc) * pv.dc_derate  # W per kWp
    return pd.DataFrame({"poa": poa_g, "tcell": tcell, "pdc_w_per_kwp": pdc.clip(lower=0)})


def pump_flow_m3h(p_dc_w: np.ndarray, kwp: float, pump: Pump) -> tuple[np.ndarray, np.ndarray]:
    """Hourly flow (m3/h) and electrical input (W) for array DC power p_dc_w (W)."""
    p_rated = pump.pump_to_pv * kwp * 1000.0
    p_in = np.minimum(pump.eta_ctrl * p_dc_w, p_rated)
    p_in = np.where(p_in >= pump.min_load * p_rated, p_in, 0.0)
    q = pump.eta_ww * p_in / (RHO_W * G * pump.tdh_m) * 3600.0
    if pump.well_max_m3h is not None:
        cap = np.minimum(q, pump.well_max_m3h)
        p_in = np.where(q > 0, p_in * cap / np.where(q > 0, q, 1), 0)
        q = cap
    return q, p_in


def daily_pump_capacity(p: Params, kwp: float) -> pd.DataFrame:
    """Per local day (Asia/Dhaka): max pumpable volume (m3), the electrical energy it needs (kWh),
    PV DC energy available (kWh), and POA insolation (kWh m-2)."""
    hv = pv_per_kwp(p.pv)
    pdc = hv["pdc_w_per_kwp"].to_numpy() * kwp
    q, p_in = pump_flow_m3h(pdc, kwp, p.pump)
    df = pd.DataFrame({"v_max": q, "e_pump": p_in / 1000.0, "e_pv": pdc / 1000.0, "poa": hv["poa"] / 1000.0},
                      index=hv.index.tz_convert("Asia/Dhaka"))
    out = df.groupby(df.index.date).sum()
    out.index = pd.to_datetime(out.index)
    out.index.name = "date"
    return out


def hydraulic_energy_kwh(volume_m3, tdh_m):
    return RHO_W * G * np.asarray(volume_m3) * tdh_m / 3.6e6
