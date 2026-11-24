"""Analog-ensemble scenario generation for SS-MPC.

For lead k, the pool contains (forecast, observation) pairs from out-of-fold predictions on training years.
Given today's forecast, the M pool entries with the nearest standardised forecast vector (same lead, same
season window) are selected and their observed outcomes are sampled as scenarios. Leads are sampled
independently (inter-day correlation is not represented; a documented limitation).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


class AnalogPool:
    def __init__(self, pool: pd.DataFrame, m: int = 40, doy_window: int = 45, seed: int = 20261124):
        """pool columns: lead, doy, p_wet, amt_pred, rs_pred, rain_obs, rs_obs."""
        self.m, self.w = m, doy_window
        self.rng = np.random.default_rng(seed)
        self.by_lead = {k: g.reset_index(drop=True) for k, g in pool.groupby("lead")}
        self.scale = {k: g[["p_wet", "amt_pred", "rs_pred"]].std().replace(0, 1).to_numpy() for k, g in self.by_lead.items()}

    def sample(self, lead: int, doy: int, p_wet: float, amt: float, rs: float, n: int) -> tuple[np.ndarray, np.ndarray]:
        g = self.by_lead[lead]
        d = np.abs(((g["doy"].to_numpy() - doy + 183) % 366) - 183)
        cand = g[d <= self.w]
        if len(cand) < self.m:
            cand = g
        x = (cand[["p_wet", "amt_pred", "rs_pred"]].to_numpy() - np.array([p_wet, amt, rs])) / self.scale[lead]
        idx = np.argsort((x ** 2).sum(axis=1))[: self.m]
        pick = self.rng.choice(idx, size=n, replace=True)
        return cand["rain_obs"].to_numpy()[pick], cand["rs_obs"].to_numpy()[pick]
