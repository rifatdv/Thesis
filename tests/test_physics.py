"""Verification tests for the physical models. Run: .venv/Scripts/python -m pytest -q tests"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from solarintel.et0 import et0_pm, wind_2m  # noqa: E402
from solarintel.paddy import SoilParams, ks, step, water_level_mm, w_at_level  # noqa: E402
from solarintel.pump import G, RHO, Pump  # noqa: E402

S = SoilParams(theta_sat=0.50, theta_fc=0.36, theta_wp=0.22)


def test_fao56_example18():
    # FAO-56 Example 18, Brussels 6 July: ET0 = 3.9 mm/d (u10 = 2.78 m/s -> u2 = 2.078 m/s)
    assert wind_2m(2.78, 10) == pytest.approx(2.078, abs=0.002)
    assert et0_pm(21.5, 12.3, 22.07, 2.078, 1.409, 187, 50.80, 100) == pytest.approx(3.9, abs=0.05)


@pytest.mark.parametrize("h", [0.0, 20.0, 140.0])
@pytest.mark.parametrize("w_frac", [0.45, 0.8, 1.0])
@pytest.mark.parametrize("rain,irr", [(0, 0), (8, 0), (0, 40), (250, 30)])
def test_water_balance_closes(h, w_frac, rain, irr):
    w = S.w_wp + w_frac * (S.w_sat - S.w_wp)
    r = step(h, w, rain, irr, 5.0, 1.15, S)
    assert abs(r["balance_err"]) < 1e-9
    assert r["h"] >= 0 and r["h"] <= S.bund_mm + 1e-9
    assert S.w_wp - 1e-9 <= r["w"] <= S.w_sat + 1e-9


def test_levels_and_stress():
    assert water_level_mm(30, S.w_sat, S) == 30
    assert water_level_mm(0, w_at_level(-150, S), S) == pytest.approx(-150)
    assert ks(S.w_sat, 0, S) == 1.0 and ks(S.w_wp, 0, S) == 0.0


def test_pump_physics():
    p = Pump(q_bep_m3h=40, h_static_m=18)
    ptab, qtab, htab, n = p.curve()
    assert qtab[0] == pytest.approx(0, abs=1e-6) and np.all(np.diff(qtab) >= -1e-9) and np.all(np.diff(ptab[1:]) > 0)
    assert qtab[-1] == pytest.approx(40, rel=1e-6)           # BEP at rated speed by construction
    q, pu = p.flow_from_power([0.0, 50.0, 1e9])
    assert q[0] == 0 and q[1] == 0 and q[2] == pytest.approx(40, rel=1e-3)
    qq, pp = p.flow_from_power([p.p_rated_w * 0.7])
    hh = 18 + p.k * qq[0] ** 2
    eta = p.eta_p(qq[0], np.interp(qq[0], qtab, n)) * p.eta_motor * p.eta_vfd
    assert pp[0] * eta == pytest.approx(RHO * G * qq[0] / 3600 * hh, rel=1e-2)  # hydraulic power identity
    q_deep, _ = p.flow_from_power([p.p_rated_w * 0.7], h_static_m=24)
    assert q_deep[0] < qq[0]                                     # more head -> less flow


def test_pv_module_stc():
    from solarintel.pv import module
    import pvlib
    m = module()
    params = pvlib.pvsystem.calcparams_cec(1000, 25, m["alpha_sc"], m["a_ref"], m["I_L_ref"], m["I_o_ref"],
                                           m["R_sh_ref"], m["R_s"], m["Adjust"])
    assert pvlib.pvsystem.max_power_point(*params)["p_mp"] == pytest.approx(400, rel=0.02)


def test_pump_start_threshold_resolution_independent_and_scalable():
    """D-6B-007: start-up power is explicit; interpolation resolution must not change on/off decisions."""
    import numpy as np
    from solarintel.pump import Pump
    pump = Pump(q_bep_m3h=78.2, h_static_m=15.0)
    p = np.linspace(0, 8000, 4001)
    q400, _ = pump.flow_from_power(p, 15.0, npts=400)
    q40k, _ = pump.flow_from_power(p, 15.0, npts=40000)
    assert np.array_equal(q400 > 0, q40k > 0)
    assert np.isinf(pump.start_power_w(pump.h0 + 1.0))          # cannot lift above shut-off head
    from dataclasses import replace
    assert replace(pump, start_scale=0.5).start_power_w() < pump.start_power_w() < replace(pump, start_scale=1.5).start_power_w()
