"""FAO-56 Penman-Monteith reference evapotranspiration, daily time step (Allen et al., 1998).
Equation numbers refer to FAO Irrigation and Drainage Paper No. 56."""
from __future__ import annotations

import numpy as np

SIGMA = 4.903e-9  # Stefan-Boltzmann constant, MJ K-4 m-2 d-1


def svp(t_c):
    """Saturation vapour pressure e°(T), kPa (Eq. 11)."""
    return 0.6108 * np.exp(17.27 * t_c / (t_c + 237.3))


def wind_2m(u_z, z_m):
    """Convert wind speed measured at height z to 2 m (Eq. 47)."""
    return u_z * 4.87 / np.log(67.8 * z_m - 5.42)


def ra(lat_deg, doy):
    """Extraterrestrial radiation Ra, MJ m-2 d-1 (Eqs. 21-25)."""
    phi = np.deg2rad(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    dec = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    return 24 * 60 / np.pi * 0.0820 * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))


def et0_pm(tmax, tmin, rs, u2, ea, doy, lat_deg, elev_m, pressure_kpa=None, albedo=0.23):
    """Daily ET0 (mm d-1). rs: MJ m-2 d-1; u2: m s-1 at 2 m; ea: actual vapour pressure, kPa."""
    tmax, tmin, rs, u2, ea = (np.asarray(x, float) for x in (tmax, tmin, rs, u2, ea))
    tmean = (tmax + tmin) / 2.0
    p = 101.3 * ((293 - 0.0065 * elev_m) / 293) ** 5.26 if pressure_kpa is None else np.asarray(pressure_kpa)  # Eq. 7
    gamma = 0.665e-3 * p                                                    # Eq. 8
    delta = 4098 * svp(tmean) / (tmean + 237.3) ** 2                        # Eq. 13
    es = (svp(tmax) + svp(tmin)) / 2                                        # Eq. 12
    rso = (0.75 + 2e-5 * elev_m) * ra(lat_deg, doy)                         # Eq. 37
    rns = (1 - albedo) * rs                                                 # Eq. 38
    ratio = np.clip(rs / rso, 0.25, 1.0)
    rnl = SIGMA * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2 * (0.34 - 0.14 * np.sqrt(ea)) * (1.35 * ratio - 0.35)  # Eq. 39
    rn = rns - rnl                                                          # Eq. 40
    return (0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea)) / (delta + gamma * (1 + 0.34 * u2))  # Eq. 6
