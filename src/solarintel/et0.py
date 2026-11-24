"""FAO-56 Penman-Monteith reference evapotranspiration (Allen et al., 1998), daily step.
Equation numbers refer to FAO Irrigation and Drainage Paper 56."""
from __future__ import annotations

import numpy as np

SIGMA = 4.903e-9  # MJ K-4 m-2 d-1


def svp(t):  # Eq. 11, kPa
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def extraterrestrial_radiation(lat_deg, doy):  # Eqs. 21-25, MJ m-2 d-1
    phi = np.deg2rad(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    delta = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1, 1))
    return 24 * 60 / np.pi * 0.0820 * dr * (ws * np.sin(phi) * np.sin(delta)
                                            + np.cos(phi) * np.cos(delta) * np.sin(ws))


def et0_pm(tmax, tmin, rs, u2, ea, doy, lat_deg, elev_m, pressure_kpa=None):
    """Daily ET0 (mm d-1). rs MJ m-2 d-1, u2 m s-1 at 2 m, ea actual vapour pressure kPa."""
    tmax, tmin, rs, u2, ea = map(np.asarray, (tmax, tmin, rs, u2, ea))
    tmean = (tmax + tmin) / 2
    p = 101.3 * ((293 - 0.0065 * elev_m) / 293) ** 5.26 if pressure_kpa is None else np.asarray(pressure_kpa)  # Eq. 7
    gamma = 0.665e-3 * p                                                      # Eq. 8
    delta = 4098 * svp(tmean) / (tmean + 237.3) ** 2                          # Eq. 13
    es = (svp(tmax) + svp(tmin)) / 2                                          # Eq. 12
    ra = extraterrestrial_radiation(lat_deg, doy)
    rso = (0.75 + 2e-5 * elev_m) * ra                                         # Eq. 37
    rns = (1 - 0.23) * rs                                                     # Eq. 38
    rel = np.clip(rs / rso, 0.25, 1.0)
    rnl = SIGMA * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2 * (0.34 - 0.14 * np.sqrt(ea)) * (1.35 * rel - 0.35)  # Eq. 39
    rn = rns - rnl
    num = 0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea)    # Eq. 6, G = 0
    return num / (delta + gamma * (1 + 0.34 * u2))


def et0_from_power(df, lat_deg, elev_m):
    """ET0 from a POWER daily frame (uses dew point for ea, FAO-56 Eq. 14, and measured PS)."""
    return et0_pm(df["tmax"], df["tmin"], df["rs"], df["u2"], svp(df["tdew"]), df.index.dayofyear,
                  lat_deg, elev_m, pressure_kpa=df["ps"])
