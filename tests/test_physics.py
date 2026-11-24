"""Model verification tests (run with: .venv/Scripts/python -m pytest -q)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from solarintel.config import Params, SEASONS, with_changes  # noqa: E402
from solarintel.et0 import et0_pm  # noqa: E402
from solarintel.paddy import kc_curve, make_calendar, step, storage_limits  # noqa: E402
from solarintel.pv_pump import hydraulic_energy_kwh, pump_flow_m3h  # noqa: E402
from solarintel.scheduler import Inputs, Strategy, simulate  # noqa: E402

P = Params()


def test_fao56_example18():
    # FAO-56 Example 18 (Brussels, 6 July): ET0 = 3.9 mm/day
    assert et0_pm(21.5, 12.3, 22.07, 2.078, 1.409, 187, 50.80, 100) == pytest.approx(3.9, abs=0.05)


def test_kc_curve_shape():
    k = kc_curve(105)
    assert len(k) == 105 and k[0] == pytest.approx(1.05) and k.max() == pytest.approx(1.20)
    assert k[-1] == pytest.approx(0.75, abs=0.01)


@pytest.mark.parametrize("s0", [-120.0, -30.0, 0.0, 40.0, 149.0])
@pytest.mark.parametrize("rain", [0.0, 5.0, 200.0])
def test_water_balance_closure(s0, rain):
    r = step(s0, rain, 12.0, 5.0, 1.1, P)
    lhs = r["s"] - s0
    rhs = rain + 12.0 - r["etc"] - r["sp"] - r["runoff"]
    assert lhs == pytest.approx(rhs, abs=1e-9)
    assert r["s"] <= P.paddy.bund_mm + 1e-9
    assert r["s"] >= storage_limits(P)[1] - 1e-9


def test_zero_irradiance_zero_flow():
    q, pin = pump_flow_m3h(np.zeros(24), 5.0, P.pump)
    assert q.sum() == 0 and pin.sum() == 0


def test_hydraulic_identity_and_head_monotonicity():
    pdc = np.full(3, 4000.0)
    q, pin = pump_flow_m3h(pdc, 5.0, P.pump)
    # electrical * eta_ww == hydraulic power
    assert (pin * P.pump.eta_ww).sum() / 1000 == pytest.approx(hydraulic_energy_kwh(q.sum(), P.pump.tdh_m), rel=1e-9)
    deep = with_changes(P, pump=dict(gw_depth_m=25.0)).pump
    assert pump_flow_m3h(pdc, 5.0, deep)[0].sum() < q.sum()


def test_min_load_threshold():
    q, _ = pump_flow_m3h(np.array([100.0, 3000.0]), 5.0, P.pump)  # 100 W << 25% of 4 kW rated
    assert q[0] == 0 and q[1] > 0


def _synthetic_inputs(n_prep, n_field, rain=0.0, vmax=50.0, H=7):
    n = n_prep + n_field
    import pandas as pd
    z = lambda v: np.full(n + H, v, float)  # noqa: E731
    return Inputs(dates=pd.date_range("2030-01-01", periods=n), rain=z(rain), et0=z(4.0), vmax=z(vmax),
                  epump=z(vmax * 0.12), epv=z(vmax * 0.15), f_rain=np.full((n, H), rain),
                  f_vmax=np.full((n, H), vmax), f_et0=np.full((n, H), 4.0), n_prep=n_prep)


@pytest.mark.parametrize("name", ["CF", "FI", "AWD", "AWD-R", "SA-MPC"])
def test_strategies_respect_energy_and_close_balance(name):
    s = SEASONS["Boro"]
    inp = _synthetic_inputs(s.prep_days, s.field_days, vmax=40.0)
    summ, tr = simulate(s, inp, Strategy(name), P)
    assert summ["energy_violation_m3"] == 0.0
    f = tr
    dS = f["s"].iloc[-1] - f["s0"].iloc[0]
    flux = (f["rain"] + f["irr_net_mm"] - f["etc"] - f["sp"] - f["runoff"]).sum()
    assert dS == pytest.approx(flux, abs=1e-6)


def test_zero_energy_means_no_irrigation_and_reported_deficit():
    s = SEASONS["Boro"]
    inp = _synthetic_inputs(s.prep_days, s.field_days, vmax=0.0)
    st = Strategy("SA-MPC")
    summ, _ = simulate(s, inp, st, P)
    assert summ["pumped_m3"] == 0.0 and summ["viol_days"] > 0
    assert any(e[1] == "PLANNED_DEFICIT" for e in st.log)  # infeasibility is reported, not hidden


def test_wet_season_no_irrigation_needed():
    s = SEASONS["Aman"]
    inp = _synthetic_inputs(s.prep_days, s.field_days, rain=15.0)
    for name in ["AWD", "SA-MPC"]:
        summ, _ = simulate(s, inp, Strategy(name), P)
        assert summ["pumped_field_m3"] == pytest.approx(0.0, abs=1e-6)


def test_calendar_thresholds():
    cal = make_calendar(SEASONS["Boro"], P)
    assert cal.s_min[0] == 0.0 and np.isinf(cal.s_min[-1])
    assert cal.s_min[30] == pytest.approx(-P.soil.drainable_porosity * 150)
