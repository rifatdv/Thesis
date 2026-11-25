"""Solar-driven centrifugal (submersible) pump with a variable-frequency drive (VFD).

Pump curve at speed ratio n (affinity laws):   H_p(Q, n) = H0 n^2 - a Q^2
System curve:                                  H_s(Q)    = H_static + k Q^2          (H_static = depth + drawdown)
Hydraulic efficiency (parabola about BEP):     eta_p(Q/n) = eta_max [1 - ((Q/n - Q_bep)/Q_bep)^2], floored at 0.05
Electrical input power:                        P_in = rho g Q H / (eta_p eta_motor eta_vfd)
The operating point is the intersection H_p = H_s, so Q(n) = sqrt((H0 n^2 - H_static)/(a + k)); flow starts
only when H0 n^2 > H_static.
Start-up threshold (DECISION_LOG D-6B-005/007): the model has no no-flow shaft power, so P_in -> 0 as Q -> 0 and a
start-up power must be defined explicitly. It is P_in at the speed step dn = (n_max - n_min)/399 above the minimum
flowing speed n_min = sqrt(H_static/H0) (this reproduces the original 400-point table exactly), times `start_scale`
(sensitivity). It is an ASSUMPTION without a physical source and is reported as such.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

RHO, G = 1000.0, 9.80665


@dataclass(frozen=True)
class Pump:
    q_bep_m3h: float              # design flow at best efficiency point, rated speed
    h_static_m: float             # static lift + drawdown at the design condition
    friction_m_at_bep: float = 2.0
    shutoff_ratio: float = 1.30   # H0 / H_bep (typical centrifugal curve; assumption)
    eta_max: float = 0.70         # hydraulic efficiency at BEP (assumption, scenario)
    eta_motor: float = 0.88
    eta_vfd: float = 0.96
    n_max: float = 1.0
    start_scale: float = 1.0      # multiplier on the explicit start-up threshold (sensitivity; D-6B-007)
    START_STEPS = 399             # defines the start-up speed step (n_max - n_min)/399 (not a table resolution)

    @property
    def k(self):  # system friction coefficient, m per (m3/h)^2
        return self.friction_m_at_bep / self.q_bep_m3h ** 2

    @property
    def h_bep(self):
        return self.h_static_m + self.friction_m_at_bep

    @property
    def h0(self):
        return self.shutoff_ratio * self.h_bep

    @property
    def a(self):
        return (self.h0 - self.h_bep) / self.q_bep_m3h ** 2

    @property
    def p_rated_w(self):
        return self.power_in(self.q_bep_m3h, self.h_bep, 1.0)

    def eta_p(self, q, n):
        x = np.asarray(q) / np.maximum(n, 1e-9)
        return np.maximum(0.05, self.eta_max * (1 - ((x - self.q_bep_m3h) / self.q_bep_m3h) ** 2))

    def power_in(self, q_m3h, head_m, n):
        q = np.asarray(q_m3h) / 3600.0
        return RHO * G * q * head_m / (self.eta_p(q_m3h, n) * self.eta_motor * self.eta_vfd)

    def curve(self, h_static_m: float | None = None, npts: int = 400):
        """Lookup table (P_in [W], Q [m3/h], H [m], n) along speed, for the given static head."""
        hs = self.h_static_m if h_static_m is None else h_static_m
        n_min = np.sqrt(hs / self.h0) if hs < self.h0 else self.n_max
        n = np.linspace(n_min, self.n_max, npts)
        q = np.sqrt(np.maximum(self.h0 * n ** 2 - hs, 0.0) / (self.a + self.k))
        head = hs + self.k * q ** 2
        p = self.power_in(q, head, n)
        p[0] = p[1] if npts > 1 else p[0]
        return p, q, head, n

    def start_power_w(self, h_static_m: float | None = None) -> float:
        """Explicit start-up electrical power (W) at the given static head; inf if the pump cannot lift at all."""
        hs = self.h_static_m if h_static_m is None else h_static_m
        if hs >= self.h0 * self.n_max ** 2:
            return float("inf")
        n_min = np.sqrt(hs / self.h0)
        n1 = n_min + (self.n_max - n_min) / self.START_STEPS
        q1 = np.sqrt(max(self.h0 * n1 ** 2 - hs, 0.0) / (self.a + self.k))
        return self.start_scale * float(self.power_in(q1, hs + self.k * q1 ** 2, n1))

    def flow_from_power(self, p_avail_w, h_static_m: float | None = None, npts: int = 400):
        """Flow (m3/h) and power actually drawn (W) for available DC power (W); zero below the explicit start-up
        power. `npts` only sets the interpolation table resolution; the threshold does not depend on it."""
        hs = self.h_static_m if h_static_m is None else h_static_m
        p_tab, q_tab, _, _ = self.curve(hs, npts)
        p_avail = np.asarray(p_avail_w, float)
        p_use = np.minimum(p_avail, p_tab[-1])
        q = np.interp(p_use, p_tab, q_tab, left=0.0)
        on = p_use >= self.start_power_w(hs)
        return np.where(on, q, 0.0), np.where(on, p_use, 0.0)


def design_pump(q_design_m3h: float, h_static_m: float, **kw) -> Pump:
    return Pump(q_bep_m3h=q_design_m3h, h_static_m=h_static_m, **kw)
