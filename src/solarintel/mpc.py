"""Proposed scheduler: scenario-based, solar-constrained stochastic model predictive control (SS-MPC).

Each morning (day t) a two-stage stochastic linear programme is solved over horizon H and scenarios s = 1..S:

  min  w_v g(v0) + (1/S) sum_s sum_{k>=1} w_v g(v_k^s) + (1/S) sum_s sum_k [ w_u,k u_k^s + w_o o_k^s ]
  s.t. X_k^s = X_{k-1}^s + c v_k^s + R_k^s - E_k - D_k - o_k^s          (field water storage X = h + W, mm)
       X_{k-1}^s + c v_k^s <= X_tgt                                      (irrigation never above 5 cm ponding)
       X_k^s <= X_sat + bund ;  X_k^s + u_k^s >= X_min,k + m              (bund; soft stage-minimum constraint)
       0 <= v_k^s <= C_k^s ;  v_0^s = v0 for all s (non-anticipativity) ;  v0 + sum_{k>=1} v_k^s <= B_left
g(v) = 1000 v / A (gross mm), c = 1000 eta_app / A (net mm per m3). Scenarios (R_k^s, C_k^s) come from an
analog ensemble: observed outcomes on days in an out-of-fold forecast pool whose forecasts were closest to the
current forecast at the same lead. E_k = Kc ET0 (climatology); D_k is drainage linearised at the planned level.
Outputs: v0 (m3), stress probability (share of scenarios with u > 1 mm within 3 days), planned-deficit flags.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from .paddy import SoilParams, w_at_level
from .sim import TARGET_MM, SeasonInputs, Strategy


def level_to_x(level: float, soil: SoilParams) -> float:
    """Field storage X = h + W corresponding to a field-tube water level (mm)."""
    return soil.w_sat + level if level >= 0 else w_at_level(level, soil)


def drainage_at(x: float, soil: SoilParams) -> float:
    if x >= soil.w_sat:
        return soil.sp_mm_d
    return soil.sp_mm_d * max(0.0, x - soil.w_fc) / (soil.w_sat - soil.w_fc)


def ss_mpc_decision(st: Strategy, i: int, j: int, h: float, w: float, kc, lv, inp: SeasonInputs,
                    soil: SoilParams, budget_left: float) -> float:
    P = st.params
    H, margin = P.get("H", 7), P.get("margin", 10.0)
    w_v, w_u, w_o = 1.0, P.get("w_u", 20.0), P.get("w_o", 0.5)
    n = len(kc)
    if not np.isfinite(lv[j]):
        return 0.0
    idx = np.clip(np.arange(j, j + H), 0, n - 1)
    if P.get("S1"):   # ablation: deterministic MPC on the point forecast (single scenario)
        R, C = inp.fc["rain"][i][None, :H], inp.fc["cap_point"][i][None, :H]
    else:
        R, C = inp.fc["rain_scen"][i][:, :H], inp.fc["cap_scen"][i][:, :H]     # (S, H)
    S = R.shape[0]
    E = kc[idx] * inp.fc["et0"][i, :H]
    xmin = np.array([level_to_x(l, soil) if np.isfinite(l) else -1e9 for l in lv[idx]])
    sens = np.array([np.isfinite(l) and l >= 0 for l in lv[idx]])
    req = np.where(xmin > -1e8, xmin + margin, -1e9)
    D = np.array([drainage_at(x if x > -1e8 else soil.w_fc, soil) for x in req])
    X0 = h + w
    c = 1000.0 * inp.eta_app / inp.area_m2
    g = 1000.0 / inp.area_m2
    x_tgt, x_top = soil.w_sat + TARGET_MM, soil.w_sat + soil.bund_mm
    # variable layout: [v0] + per scenario s: v(1..H-1), X(0..H-1), u(0..H-1), o(0..H-1)
    nps = (H - 1) + 3 * H
    nv = 1 + S * nps

    def vi(s, k):  # pumping
        return 0 if k == 0 else 1 + s * nps + (k - 1)

    def xi(s, k): return 1 + s * nps + (H - 1) + k
    def ui(s, k): return 1 + s * nps + (H - 1) + H + k
    def oi(s, k): return 1 + s * nps + (H - 1) + 2 * H + k

    cost = np.zeros(nv)
    cost[0] = w_v * g
    lb, ub = np.zeros(nv), np.full(nv, np.inf)
    ub[0] = max(0.0, float(np.mean(C[:, 0])))
    ub[0] = min(ub[0], max(budget_left, 0.0))
    Ae_r, Ae_c, Ae_v, be = [], [], [], []
    Au_r, Au_c, Au_v, bu = [], [], [], []
    row_e = row_u = 0
    for s in range(S):
        for k in range(H):
            if k > 0:
                cost[vi(s, k)] = w_v * g / S
                ub[vi(s, k)] = max(0.0, C[s, k])
            cost[ui(s, k)] = (2 * w_u if sens[k] else w_u) / S if req[k] > -1e8 else 0.0
            if req[k] <= -1e8:
                ub[ui(s, k)] = 0.0
            cost[oi(s, k)] = w_o / S
            lb[xi(s, k)], ub[xi(s, k)] = soil.w_wp - 500, x_top
            # balance: X_k - X_{k-1} - c v_k + o_k = R - E - D
            Ae_r += [row_e, row_e, row_e]; Ae_c += [xi(s, k), vi(s, k), oi(s, k)]; Ae_v += [1.0, -c, 1.0]
            rhs = R[s, k] - E[k] - D[k]
            if k > 0:
                Ae_r.append(row_e); Ae_c.append(xi(s, k - 1)); Ae_v.append(-1.0)
            else:
                rhs += X0
            be.append(rhs); row_e += 1
            # refill cap: X_{k-1} + c v_k <= x_tgt
            Au_r.append(row_u); Au_c.append(vi(s, k)); Au_v.append(c)
            if k > 0:
                Au_r.append(row_u); Au_c.append(xi(s, k - 1)); Au_v.append(1.0); bu.append(x_tgt)
            else:
                bu.append(max(x_tgt - X0, 0.0))
            row_u += 1
            if req[k] > -1e8:   # -X - u <= -req
                Au_r += [row_u, row_u]; Au_c += [xi(s, k), ui(s, k)]; Au_v += [-1.0, -1.0]; bu.append(-req[k]); row_u += 1
        if np.isfinite(budget_left):
            Au_r += [row_u] * H; Au_c += [vi(s, k) for k in range(H)]; Au_v += [1.0] * H; bu.append(max(budget_left, 0.0)); row_u += 1
    A_eq = sp.csr_matrix((Ae_v, (Ae_r, Ae_c)), shape=(row_e, nv))
    A_ub = sp.csr_matrix((Au_v, (Au_r, Au_c)), shape=(row_u, nv))
    res = linprog(cost, A_ub=A_ub, b_ub=np.array(bu), A_eq=A_eq, b_eq=np.array(be),
                  bounds=list(zip(lb, ub)), method="highs")
    date = str(inp.dates[i].date())
    if res.status != 0:
        st.log.append((date, "LP_FAIL", res.message[:80]))
        return 0.0
    x = res.x
    u = np.array([[x[ui(s, k)] for k in range(min(3, H))] for s in range(S)])
    p_stress = float(np.mean(u.max(axis=1) > 1.0))
    st.state.setdefault("p_stress", {})[date] = p_stress
    if p_stress > 0:
        st.log.append((date, "STRESS_RISK", round(p_stress, 2)))
    v0 = float(x[0])
    # if a deficit is likely and capacity is the binding limit, use all of today's actual sunshine
    if P.get("use_full_capacity_when_risky", True) and p_stress >= P.get("risk_full", 0.5) and v0 >= ub[0] - 1e-6:
        # never request more than needed to reach the refill target after today's expected losses
        v0 = min(float(inp.cap_m3[i]), (max(0.0, x_tgt - X0) + E[0] + D[0]) / c)
    return v0
