"""Two-storage daily water balance for a bunded, puddled rice field.

States (mm):  h  ponded water depth (>= 0)
              W  water stored in the root zone of depth Zr, between W_wp (wilting) and W_sat (saturation)
Daily sequence (all fluxes limited by available water -> no double counting):
  1. inputs      h += P + I                            (rain, net irrigation)
  2. infiltration f = min(h, W_sat - W);  W += f; h -= f
  3. overflow     R = max(0, h - bund);  h -= R
  4. ET           ETa = Ks * Kc * ET0, drawn from h first, then W     (Ks = 1 while h > 0 or W >= W_fc - RAW)
  5. percolation  ponded: Dp = min(SP, h) from the pond (soil stays saturated)
                  unponded: Dp = SP * (W - W_fc)/(W_sat - W_fc) for W > W_fc (linear reservoir), from W
Mass balance: (h+W)_end - (h+W)_start = P + I - R - ETa - Dp  (verified in tests).
Field-tube water level (AWD indicator): +h if ponded, else -(W_sat - W)/phi_d (perched table depth),
with phi_d = theta_sat - theta_fc the drainable porosity.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SoilParams:
    theta_sat: float
    theta_fc: float
    theta_wp: float
    zr_mm: float = 300.0       # effective root-zone depth of puddled rice (assumption)
    p: float = 0.20            # FAO-56 Table 22 depletion fraction for rice
    sp_mm_d: float = 3.0       # seepage + percolation rate when ponded (scenario)
    bund_mm: float = 150.0     # effective bund height (assumption)

    @property
    def w_sat(self): return self.theta_sat * self.zr_mm
    @property
    def w_fc(self): return self.theta_fc * self.zr_mm
    @property
    def w_wp(self): return self.theta_wp * self.zr_mm
    @property
    def taw(self): return self.w_fc - self.w_wp
    @property
    def phi_d(self): return self.theta_sat - self.theta_fc


def water_level_mm(h: float, w: float, s: SoilParams) -> float:
    """Field-tube water level relative to soil surface (mm): + ponded, - perched water-table depth."""
    if h > 0:
        return h
    return -(s.w_sat - w) / s.phi_d


def w_at_level(level_mm: float, s: SoilParams) -> float:
    """Inverse of water_level_mm for levels <= 0: root-zone storage giving that perched water-table depth."""
    return s.w_sat + s.phi_d * level_mm


def ks(w: float, h: float, s: SoilParams) -> float:
    """FAO-56 water-stress coefficient (Eq. 84) on the root-zone depletion Dr = W_fc - W."""
    if h > 0:
        return 1.0
    dr = max(0.0, s.w_fc - w)
    raw = s.p * s.taw
    if dr <= raw:
        return 1.0
    return max(0.0, (s.taw - dr) / ((1 - s.p) * s.taw))


def step(h: float, w: float, rain: float, irr: float, et0: float, kc: float, s: SoilParams) -> dict:
    h0, w0 = h, w
    h += rain + irr
    f = min(h, max(0.0, s.w_sat - w))
    w += f
    h -= f
    runoff = max(0.0, h - s.bund_mm)
    h -= runoff
    k = ks(w, h, s)
    et_pot = kc * et0
    eta = k * et_pot
    from_h = min(h, eta)
    h -= from_h
    from_w = min(eta - from_h, max(0.0, w - s.w_wp))
    w -= from_w
    eta = from_h + from_w
    if h > 0:
        dp = min(s.sp_mm_d, h)
        h -= dp
    else:
        dp = s.sp_mm_d * max(0.0, w - s.w_fc) / max(s.w_sat - s.w_fc, 1e-9)
        dp = min(dp, max(0.0, w - s.w_fc))
        w -= dp
    return {"h": h, "w": w, "runoff": runoff, "eta": eta, "etc": et_pot, "ks": k, "perc": dp,
            "infil": f, "level": water_level_mm(h, w, s),
            "balance_err": (h + w) - (h0 + w0) - (rain + irr - runoff - eta - dp)}
