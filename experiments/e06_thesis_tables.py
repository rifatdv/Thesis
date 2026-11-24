"""Format result CSVs into thesis-ready tables (thesis/tables/*.csv). Numbers are copied, never typed."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "results" / "tables"
O = ROOT / "thesis" / "tables"
O.mkdir(parents=True, exist_ok=True)
SEAS = ["Aus", "Aman", "Boro"]
NAME = {"logit": "Logistic", "rf": "Random forest", "xgb": "XGBoost", "persist": "Persistence", "clim": "Climatology"}

# Forecast skill (leads 1, 3, 7)
f = pd.read_csv(T / "e01_forecast_skill.csv")
rows = [["Target", "Model", "Lead 1 d", "Lead 3 d", "Lead 7 d", "Lead-1 score"]]
for t, tl, sc in [("occ", "Rain occurrence (≥1 mm)", "brier"), ("amt", "Rain amount (mm)", "rmse"),
                  ("rs", "Irradiance (MJ m⁻² d⁻¹)", "rmse")]:
    for m in ["clim", "persist", "logit", "rf", "xgb"]:
        g = f[(f.target == t) & (f.model == m)].set_index("lead")
        if g.empty:
            continue
        lab = {"brier": "Brier", "rmse": "RMSE"}[sc]
        extra = f"{lab} {g.loc[1, sc]:.3f}" + (f", AUC {g.loc[1, 'auc']:.3f}" if t == "occ" else f", MAE {g.loc[1, 'mae']:.2f}")
        rows.append([tl, NAME[m]] + [f"{g.loc[k, 'skill_vs_clim']:.3f}" for k in (1, 3, 7)] + [extra])
pd.DataFrame(rows[1:], columns=rows[0]).to_csv(O / "forecast_skill.csv", index=False)

b = pd.read_csv(T / "e01_lead1_skill_bootstrap.csv")
b["Model"] = b.model.map(NAME)
b["Target"] = b.target.map({"occ": "Rain occurrence", "amt": "Rain amount", "rs": "Irradiance"})
b["Lead-1 skill (95% CI)"] = [f"{r['skill_p50']:.3f} ({r['skill_p2.5']:.3f}–{r['skill_p97.5']:.3f})" for _, r in b.iterrows()]
b[["Target", "Model", "Lead-1 skill (95% CI)"]].to_csv(O / "forecast_bootstrap.csv", index=False)

s = pd.read_csv(T / "e01_seasonal_lead1.csv")
s = s[s.model.isin(["rf", "xgb", "persist", "logit"])]
p = s.pivot_table(index=["target", "model"], columns="season_window", values="skill_vs_clim").round(3).reset_index()
p["target"] = p.target.map({"occ": "Rain occurrence", "amt": "Rain amount", "rs": "Irradiance"})
p["model"] = p.model.map(NAME)
p.rename(columns={"target": "Target", "model": "Model"}).to_csv(O / "forecast_seasonal.csv", index=False)

# Design sizing
z = pd.read_csv(T / "e02_design_sizing.csv")
z = z[["gw_depth_m", "tdh_m", "season", "design_net_mm_d", "design_gross_m3_d", "hydraulic_kwh_d", "electric_kwh_d",
       "dc_yield_kwh_per_kwp_d", "kwp"]]
z.columns = ["Groundwater depth (m)", "TDH (m)", "Season", "Peak net demand (mm d⁻¹)", "Gross volume (m³ d⁻¹ ha⁻¹)",
             "Hydraulic energy (kWh d⁻¹)", "Electrical energy (kWh d⁻¹)", "PV yield (kWh kWp⁻¹ d⁻¹)", "PV size (kWp ha⁻¹)"]
z.round(2).to_csv(O / "design_sizing.csv", index=False)

# Requirement (unconstrained AWD vs CF)
r = pd.read_csv(T / "e03_requirement.csv")
r = r[["season", "strategy", "rain_mm", "etc_mm", "sp_mm", "runoff_mm", "prep_mm_gross", "field_mm_gross", "pumped_mm"]]
r.columns = ["Season", "Strategy", "Rain (mm)", "ETc (mm)", "S+P (mm)", "Overflow (mm)", "Land prep. gross (mm)",
             "Field-period gross (mm)", "Total gross (mm)"]
r["Season"] = pd.Categorical(r.Season, SEAS)
r.sort_values(["Season", "Strategy"]).round(0).to_csv(O / "requirement.csv", index=False)

# Main summary (subset of columns)
m = pd.read_csv(T / "e03_main_summary.csv")
m[["Season", "Strategy", "Pumped (m3/ha)", "Energy (kWh)", "Solar util. (%)", "Viol. days", "ET deficit (mm)",
   "Runoff (mm)"]].rename(columns={"Pumped (m3/ha)": "Pumped, m³ ha⁻¹ median [IQR]",
                                   "Energy (kWh)": "Pump energy, kWh", "Viol. days": "Violation days"}
                          ).to_csv(O / "main_summary.csv", index=False)

# Paired tests
t = pd.read_csv(T / "e02_tests.csv")
t = t[["season", "comparison", "median_rel_diff_pct", "years_a_less", "p_wilcoxon_less", "median_viol_a", "median_viol_b",
       "median_viol_diff", "p_noninferiority_margin1"]]
t["p_wilcoxon_less"] = t.p_wilcoxon_less.map(lambda v: "<0.001" if v < 0.001 else f"{v:.3f}")
t["p_noninferiority_margin1"] = t.p_noninferiority_margin1.map(lambda v: "<0.001" if v < 0.001 else f"{v:.3f}")
t["median_rel_diff_pct"] = t.median_rel_diff_pct.round(1)
t.columns = ["Season", "Comparison (A vs B)", "Median Δ pumped (%)", "Years A<B (of 11)", "p (A<B)",
             "Viol. A", "Viol. B", "Median Δ viol.", "p (non-inferiority, +1 d)"]
t.to_csv(O / "tests.csv", index=False)

# H4
h = pd.read_csv(T / "e03_h4_min_pv.csv")
h.columns = ["Season", "Strategy", "Min. multiple (median ≤2 d)", "Min. PV (kWp ha⁻¹)", "Min. multiple (mean ≤2 d)"]
h.round(2).to_csv(O / "h4.csv", index=False)

# Fixed array sensitivity
fx = pd.read_csv(T / "e03_fixed_array_summary.csv")
pv = fx.pivot_table(index=["set", "season"], columns="strategy", values=["pumped", "viol_mean"]).reset_index()
pv.columns = ["Scenario", "Season", "Pumped AWD", "Pumped CF", "Pumped SA-MPC", "Viol. AWD (mean)", "Viol. CF (mean)",
              "Viol. SA-MPC (mean)"]
pv["Saving vs AWD (%)"] = (100 * (1 - pv["Pumped SA-MPC"] / pv["Pumped AWD"])).round(1)
order = ["gw=8m", "gw=15m (base)", "gw=20m", "gw=25m", "eta_ww=0.35", "eta_ww=0.55"]
pv["Scenario"] = pd.Categorical(pv.Scenario, order); pv["Season"] = pd.Categorical(pv.Season, SEAS)
pv = pv.sort_values(["Scenario", "Season"])
pv[["Scenario", "Season", "Pumped AWD", "Pumped SA-MPC", "Saving vs AWD (%)", "Viol. AWD (mean)",
    "Viol. SA-MPC (mean)"]].round(1).to_csv(O / "fixed_array.csv", index=False)

# Sensitivity (re-sized): S+P only (others are scale invariant)
se = pd.read_csv(T / "e03_sensitivity_summary.csv", header=[0, 1], index_col=[0, 1])
se.columns = [" ".join([c for c in col if not c.startswith("Unnamed")]).strip() for col in se.columns]
se = se.reset_index()
se.columns = ["Scenario", "Season"] + list(se.columns[2:])
se = se[se.Scenario.isin(["SP=1.5", "base", "SP=5"])]
se = se[["Scenario", "Season", "kwp", "pumped AWD", "pumped SA-MPC", "saving_pct", "viol_mean AWD", "viol_mean SA-MPC"]]
se.columns = ["Scenario", "Season", "Design PV (kWp ha⁻¹)", "Pumped AWD", "Pumped SA-MPC", "Saving (%)",
              "Viol. AWD (mean)", "Viol. SA-MPC (mean)"]
se.round(2).to_csv(O / "sens_sp.csv", index=False)

# Ablation
a = pd.read_csv(T / "e03_ablation_summary.csv", header=[0, 1], index_col=0)
a.columns = [f"{c0} {c1}" for c0, c1 in a.columns]
a = a.reset_index()
lab = {"clim, λ=0.5": "Climatological forecasts", "ml, λ=0.5": "RF forecasts (proposed)", "xgb, λ=0.5": "XGBoost forecasts",
       "perfect, λ=0.5": "Perfect forecasts", "ml, λ=0.0": "RF, rain ignored (λ=0)", "ml, λ=1.0": "RF, full rain (λ=1)",
       "no_buffer": "No terminal buffer", "no_opportunistic": "No opportunistic pumping",
       "no_buffer_no_opp": "Neither (plain LP)"}
a["variant"] = a.variant.map(lab)
a = a.set_index("variant").loc[list(lab.values())].reset_index()
a = a[["variant", "pumped Aus", "pumped Aman", "pumped Boro", "viol_mean Aus", "viol_mean Aman", "viol_mean Boro"]]
a.columns = ["SA-MPC variant", "Pumped Aus", "Pumped Aman", "Pumped Boro", "Viol. Aus", "Viol. Aman", "Viol. Boro"]
a.round(1).to_csv(O / "ablation.csv", index=False)

c = pd.read_csv(T / "e03_cap_summary.csv")
c.columns = ["Strategy", "Pumped (m³)", "Violation days", "ET deficit (mm)", "Unmet desired (m³)", "Cap (m³)"]
c[["Strategy", "Cap (m³)", "Pumped (m³)", "Violation days", "ET deficit (mm)"]].round(1).to_csv(O / "cap.csv", index=False)

e = pd.read_csv(T / "e04_explanation_audit.csv", index_col=0)["value"]
pd.DataFrame([["Template explanations generated (EN + BN)", int(e.explanations)],
              ["Unsupported numbers in template explanations", int(e.unsupported_numbers_in_templates)],
              ["Adversarial substitutions injected", int(e.adversarial_cases)],
              ["Substitutions detected", int(e.adversarial_detected)],
              ["Detection rate (%)", f"{100 * e.detection_rate:.2f}"],
              ["Substitutions equal to another legitimate number", int(e.collisions_with_allowed)],
              ["Detection rate excluding such collisions (%)", f"{100 * e.detection_rate_excl_collisions:.2f}"]],
             columns=["Quantity", "Value"]).to_csv(O / "explain_audit.csv", index=False)

ag = pd.read_csv(T / "e00_power_era5_agreement.csv", index_col=0)["value"]
pd.DataFrame([["Daily rainfall correlation (r)", f"{ag.daily_r:.2f}"], ["Monthly rainfall correlation (r)", f"{ag.monthly_r:.2f}"],
              ["Mean annual rainfall, POWER (mm)", f"{ag.annual_mean_power_mm:.0f}"],
              ["Mean annual rainfall, ERA5 (mm)", f"{ag.annual_mean_era5_mm:.0f}"],
              ["Wet-day (≥1 mm) frequency POWER / ERA5", f"{ag.wet_day_freq_power:.3f} / {ag.wet_day_freq_era5:.3f}"],
              ["POWER wet days also wet in ERA5", f"{ag.wet_day_hit_rate:.3f}"],
              ["Daily irradiance correlation (r)", f"{ag.rs_daily_r:.2f}"],
              ["Annual irradiance trend, Kendall τ (p)", f"{ag.rs_trend_kendall_tau:.2f} ({ag.rs_trend_p:.4f})"],
              ["PV yield trend (kWh kWp⁻¹ yr⁻¹ per year)", f"{ag.pv_yield_slope_kwh_kwp_per_yr:.1f}"],
              ["Mean PV DC yield 2001–2014 / 2015–2025 (kWh kWp⁻¹)",
               f"{ag.pv_yield_mean_2001_2014:.0f} / {ag.pv_yield_mean_2015_2025:.0f}"]],
             columns=["Quantity", "Value"]).to_csv(O / "data_agreement.csv", index=False)

mc = pd.read_csv(T / "e00_monthly_climatology.csv", index_col=0)
mc.index = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
mc = mc.round(1).reset_index()
mc.columns = ["Month", "Rain (mm)", "Irradiance (MJ m⁻² d⁻¹)", "ET₀ (mm d⁻¹)", "Tmax (°C)", "Tmin (°C)", "RH (%)", "Wet days"]
mc.to_csv(O / "climatology.csv", index=False)

sw = pd.read_csv(T / "e00_season_weather.csv")
g = sw.groupby("season").agg(rain=("rain_mm", "median"), rain_lo=("rain_mm", "min"), rain_hi=("rain_mm", "max"),
                             et0=("et0_mm", "median"), spell=("dry_spell_max_d", "median"),
                             spell_hi=("dry_spell_max_d", "max")).reindex(SEAS)
pd.DataFrame([[s, f"{r.rain:.0f} ({r.rain_lo:.0f}–{r.rain_hi:.0f})", f"{r.et0:.0f}", f"{r.spell:.0f} ({r.spell_hi:.0f})"]
              for s, r in g.iterrows()],
             columns=["Season", "Field-period rain, median (range), mm", "ET₀, median, mm",
                      "Longest dry spell, median (max), d"]).to_csv(O / "season_weather.csv", index=False)
print("tables written:", sorted(x.name for x in O.glob("*.csv")))
