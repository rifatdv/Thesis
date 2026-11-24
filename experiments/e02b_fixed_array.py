"""E02b: sensitivity with the PV array FIXED at the base design (3.38 kWp/ha at 15 m groundwater depth),
so that deeper heads / lower efficiencies tighten the energy constraint."""
import sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.config import Params, with_changes  # noqa: E402
from solarintel.harness import design_kwp, run_batch  # noqa: E402
from solarintel.scheduler import Strategy  # noqa: E402
P = Params(); K = design_kwp(P)["kwp"]
sets = {"gw=8m": dict(pump=dict(gw_depth_m=8.0)), "gw=15m (base)": {}, "gw=20m": dict(pump=dict(gw_depth_m=20.0)),
        "gw=25m": dict(pump=dict(gw_depth_m=25.0)), "eta_ww=0.35": dict(pump=dict(eta_ww=0.35)),
        "eta_ww=0.55": dict(pump=dict(eta_ww=0.55))}
out = []
for name, ch in sets.items():
    pp = with_changes(P, **ch) if ch else P
    d, _ = run_batch(pp, [Strategy("CF"), Strategy("AWD"), Strategy("SA-MPC")], ("Aus", "Aman", "Boro"),
                     range(2015, 2026), kwp=K, fsource="ml", extra={"set": name, "tdh_m": pp.pump.tdh_m})
    out.append(d)
out = pd.concat(out)
out.round(4).to_csv(ROOT / "results" / "tables" / "e02b_fixed_array.csv", index=False)
g = out.groupby(["set", "season", "strategy"]).agg(pumped=("pumped_m3", "median"), viol_mean=("viol_days", "mean"),
                                                   etdef=("et_deficit_mm", "mean")).reset_index()
g.round(2).to_csv(ROOT / "results" / "tables" / "e03_fixed_array_summary.csv", index=False)
print(g.pivot_table(index=["set", "season"], columns="strategy", values=["pumped", "viol_mean"]).round(1).to_string())
