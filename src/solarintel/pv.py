"""Hourly PV array DC output with pvlib using a real module from the CEC database.

Chain: GHI (NASA POWER hourly, UTC, interval-start label) -> solar position at interval mid-point
-> Erbs decomposition -> Perez transposition -> Faiman cell temperature -> CEC single-diode model
(maximum power point; the pump controller is assumed to track the MPP) -> DC losses.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import pvlib

MODULE_NAME = "Jinko_Solar__Co___Ltd_JKM400M_72L"


@dataclass(frozen=True)
class PVConfig:
    tilt: float = 24.0          # ~ site latitude, maximises annual yield (assumption, sensitivity)
    azimuth: float = 180.0      # due south
    albedo: float = 0.20
    dc_loss: float = 0.07       # soiling 3 % + mismatch 2 % + DC wiring 2 % (assumption)


@lru_cache(maxsize=1)
def module() -> pd.Series:
    return pvlib.pvsystem.retrieve_sam("CECMod")[MODULE_NAME]


def module_power_hourly(hourly: pd.DataFrame, lat: float, lon: float, elev: float,
                        cfg: PVConfig = PVConfig()) -> pd.DataFrame:
    """hourly: UTC-indexed frame with ghi (W m-2), tair (°C), wind (m s-1). Returns per-module DC power (W)."""
    ghi = hourly["ghi"].clip(lower=0).fillna(0.0)
    mid = hourly.index + pd.Timedelta(minutes=30)
    sp = pvlib.solarposition.get_solarposition(mid, lat, lon, altitude=elev)
    sp.index = hourly.index
    dni_extra = pd.Series(np.asarray(pvlib.irradiance.get_extra_radiation(mid)), index=hourly.index)
    dec = pvlib.irradiance.erbs(ghi, sp["zenith"], mid.dayofyear)
    am = pvlib.atmosphere.get_relative_airmass(sp["apparent_zenith"])
    poa = pvlib.irradiance.get_total_irradiance(cfg.tilt, cfg.azimuth, sp["apparent_zenith"], sp["azimuth"],
                                                dni=dec["dni"], ghi=ghi, dhi=dec["dhi"], dni_extra=dni_extra,
                                                airmass=am, albedo=cfg.albedo, model="perez")
    g = poa["poa_global"].clip(lower=0).fillna(0.0)
    tc = pvlib.temperature.faiman(g, hourly["tair"], hourly["wind"])
    m = module()
    params = pvlib.pvsystem.calcparams_cec(g, tc, m["alpha_sc"], m["a_ref"], m["I_L_ref"], m["I_o_ref"],
                                           m["R_sh_ref"], m["R_s"], m["Adjust"])
    mpp = pvlib.pvsystem.max_power_point(*params, method="newton")
    p = pd.Series(np.nan_to_num(np.asarray(mpp["p_mp"]), nan=0.0), index=hourly.index).clip(lower=0)
    return pd.DataFrame({"poa": g, "tcell": tc, "p_module_w": p * (1 - cfg.dc_loss)})
