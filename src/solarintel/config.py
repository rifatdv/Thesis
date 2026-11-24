"""Central parameters. Every value is tagged: [SOURCE: ...], [DERIVED: ...] or [ASSUMPTION/SCENARIO]."""
from __future__ import annotations

from datetime import date, timedelta

from .sim import Season


def week_start(year: int, std_week: int) -> date:
    """Start date of an agro-meteorological standard week (week 1 = 1-7 January)."""
    return date(year, 1, 1) + timedelta(days=7 * (std_week - 1))


# Crop calendars [SOURCE: BAMIS/DAE Crop Weather Calendars, Rajshahi Region (Districts: Rajshahi,
# Chapainawabganj, Naogaon, Natore): Boro 5105.pdf, Aus 5072.pdf, Aman 5085.pdf, retrieved 2026-11-24].
# Transplanting date = middle of the BAMIS transplanting window; harvest = middle of the maturity-to-harvest window;
# sensitive (ponded) window = start of heading to end of flowering + 1 week.
BAMIS_WEEKS = {
    #        transplanting  heading  flowering  maturity/harvest   total duration (BAMIS)
    "Boro": dict(tp=(1, 4), heading=13, flowering=14, harvest=(17, 19), duration="150-155 d"),
    "Aus":  dict(tp=(23, 25), heading=31, flowering=33, harvest=(36, 37), duration="126 d"),
    "Aman": dict(tp=(27, 30), heading=36, flowering=38, harvest=(41, 42), duration="133 d"),
}
PREP_DAYS = 7  # land soaking + puddling before transplanting [ASSUMPTION]


def season(name: str, year: int = 2021) -> tuple[Season, date]:
    w = BAMIS_WEEKS[name]
    tp = week_start(year, w["tp"][0]) + (week_start(year, w["tp"][1] + 1) - week_start(year, w["tp"][0])) / 2
    hv = week_start(year, w["harvest"][0]) + (week_start(year, w["harvest"][1] + 1) - week_start(year, w["harvest"][0])) / 2
    n = (hv - tp).days
    sens_start = (week_start(year, w["heading"]) - tp).days
    sens_end = (week_start(year, w["flowering"] + 2) - tp).days
    final = (week_start(year, w["harvest"][0]) - tp).days
    s = Season(name=name, transplant_mmdd=tp.strftime("%m-%d"), field_days=n, prep_days=PREP_DAYS,
               variety="BAMIS regional calendar", flower_window=(n - sens_start, n - sens_end),
               final_drain_days=max(n - final, 7))
    return s, tp


# Soil-hydraulic parameters are derived per site from SoilGrids (data.soil_params).
SP_MM_D = 3.0          # seepage + percolation when ponded [SCENARIO 1.5-5; puddled clay]
ZR_MM = 500.0          # root zone: lower bound of FAO-56 Table 22 rice rooting depth (0.5-1.0 m) [SOURCE]
BUND_MM = 150.0        # effective bund height [ASSUMPTION]
ETA_APP = 0.80         # conveyance + application efficiency [SCENARIO 0.65-0.95]
AREA_M2 = 10_000.0     # reference command area: 1 ha

# Hydraulics [SCENARIO: no site groundwater records are publicly available (BWDB portal requires login;
# BMDA irrigation portal unreachable)].
GW_DEPTH_M = 12.0      # dry-season static water level below ground (base); sensitivity 6-25 m
DRAWDOWN_M = 3.0
FRICTION_M = 2.0
ETA_PUMP_MAX = 0.70    # hydraulic efficiency at BEP [ASSUMPTION; sensitivity 0.55-0.80]

# PV [SOURCE: CEC module database bundled with pvlib: Jinko JKM400M-72L, 400.3 W STC]
MODULE_W = 400.32
GHI_TO_PV = None
