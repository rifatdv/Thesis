"""Central, documented parameter set. Every value is either sourced (see `source`) or an
explicitly labelled ASSUMPTION/SCENARIO that is varied in sensitivity analysis."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

LAT, LON, ELEV_M = 24.80, 88.93, 24.26   # NASA POWER grid point elevation (header of daily file)
RHO_W, G = 1000.0, 9.80665               # kg m-3, m s-2


@dataclass(frozen=True)
class Season:
    name: str
    transplant_mmdd: str     # representative transplanting date (ASSUMPTION, typical window)
    field_days: int          # transplanting -> harvest
    variety: str             # reference variety for duration
    prep_days: int = 10      # land soaking + puddling period before transplanting
    theta0: str = "mid"      # initial soil moisture at start of land preparation ("mid" = halfway FC-WP, "fc")


# Durations: BRRI dhan28 ~140 d, BRRI dhan48 ~115 d, BRRI dhan49 ~135 d total growth duration
# (BRRI variety descriptions); field duration = total minus seedbed period (ASSUMPTION ~25-35 d).
SEASONS = {
    "Boro": Season("Boro", "01-25", 105, "BRRI dhan28", theta0="mid"),
    "Aus":  Season("Aus",  "04-20", 90,  "BRRI dhan48", theta0="mid"),
    "Aman": Season("Aman", "07-25", 105, "BRRI dhan49", theta0="fc"),
}


@dataclass(frozen=True)
class Soil:
    """Derived from ISRIC SoilGrids 2.0 point query (0-30 cm means), see data/metadata."""
    bulk_density: float = 1.35   # g cm-3 (SoilGrids bdod 132-137 cg cm-3)
    theta_fc: float = 0.332      # m3 m-3 (wv0033, 0-30 cm mean)
    theta_wp: float = 0.209      # m3 m-3 (wv1500, 0-30 cm mean)
    particle_density: float = 2.65

    @property
    def porosity(self) -> float:
        return 1.0 - self.bulk_density / self.particle_density

    @property
    def drainable_porosity(self) -> float:
        return self.porosity - self.theta_fc


@dataclass(frozen=True)
class Paddy:
    sp_ponded: float = 3.0        # seepage+percolation when ponded, mm d-1 (SCENARIO 1.5-5)
    sp_unponded_ratio: float = 0.5  # SP multiplier when water table below surface (ASSUMPTION)
    bund_mm: float = 150.0        # bund height; storage above spills (ASSUMPTION)
    target_mm: float = 50.0       # refill target ponding depth (AWD practice: re-flood to ~5 cm)
    awd_depth_mm: float = 150.0   # "safe AWD": water table not below 15 cm (Bouman et al., 2007)
    root_zone_mm: float = 400.0   # effective rooting depth for stress function (ASSUMPTION)
    puddle_depth_mm: float = 300.0  # soil depth saturated during land preparation (ASSUMPTION)
    sens_early_days: int = 14     # keep ponded after transplanting (recovery)
    flower_window: tuple = (37, 23)  # keep ponded from (dur-37) to (dur-23) d after transplant
    final_drain_days: int = 14    # stop irrigation before harvest
    kc: tuple = (1.05, 1.20, 0.75)  # FAO-56 Table 12 rice: Kc_ini, Kc_mid, Kc_end (end 0.90-0.60)
    stage_frac: tuple = (0.20, 0.25, 0.35, 0.20)  # FAO-56 Table 11 rice 30/30/60/30 rescaled


@dataclass(frozen=True)
class PVSystem:
    tilt: float = 24.0            # deg, ~latitude
    azimuth: float = 180.0        # south-facing
    albedo: float = 0.20
    gamma_pdc: float = -0.0047    # 1/K, PVWatts v5 "standard" module (Dobos 2014)
    dc_derate: float = 0.91       # soiling+mismatch+wiring+nameplate+LID (ASSUMPTION, no inverter)


@dataclass(frozen=True)
class Pump:
    gw_depth_m: float = 15.0      # static water level below ground (SCENARIO 8/15/25 m; see thesis)
    drawdown_m: float = 3.0       # (ASSUMPTION)
    friction_m: float = 2.0       # pipe + fittings + outlet (ASSUMPTION)
    eta_ww: float = 0.45          # wire-to-water efficiency motor+pump (SCENARIO 0.35-0.55)
    eta_ctrl: float = 0.95        # MPPT/VFD controller efficiency (ASSUMPTION)
    pump_to_pv: float = 0.80      # rated electrical input power / PV kWp (ASSUMPTION)
    min_load: float = 0.25        # fraction of rated power below which no flow (ASSUMPTION)
    well_max_m3h: float | None = None  # well yield cap if known (none known for site)

    @property
    def tdh_m(self) -> float:
        return self.gw_depth_m + self.drawdown_m + self.friction_m


@dataclass(frozen=True)
class Farm:
    area_m2: float = 10_000.0     # 1 ha reference command area
    eta_conv: float = 0.85        # conveyance/application efficiency (SCENARIO 0.7-0.95)
    pv_kwp: float | None = None   # None -> conventional design sizing (see sizing.py)
    seasonal_cap_m3: float | None = None  # groundwater withdrawal cap per season (SCENARIO only)


@dataclass(frozen=True)
class Params:
    soil: Soil = field(default_factory=Soil)
    paddy: Paddy = field(default_factory=Paddy)
    pv: PVSystem = field(default_factory=PVSystem)
    pump: Pump = field(default_factory=Pump)
    farm: Farm = field(default_factory=Farm)


def with_changes(p: Params, **kw) -> Params:
    """with_changes(p, pump=dict(gw_depth_m=25)) -> new Params."""
    out = p
    for part, ch in kw.items():
        out = replace(out, **{part: replace(getattr(out, part), **ch)})
    return out
