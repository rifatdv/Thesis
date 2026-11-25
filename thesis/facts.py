"""Single source of truth for every number quoted in the thesis.
Computes facts from the verified artefacts (frozen data, results/tables, results/scheduling, results/llm, models/)
and writes thesis/facts.json plus the result tables embedded in the chapters (thesis/tables/*.csv).
Run: .venv/Scripts/python.exe thesis/facts.py"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
T, S, TT = ROOT / "results" / "tables", ROOT / "results" / "scheduling", ROOT / "thesis" / "tables"
TT.mkdir(exist_ok=True)
F = {}
SITES = ["Porsha", "Niamatpur", "Naogaon Sadar", "Atrai"]
SEASONS = ["Aus", "Aman", "Boro"]
# professional labels for thesis tables (independent review, item 21)
STRAT = {"FIXED": "Fixed schedule", "AWD": "Conventional AWD", "RAIN-AWARE": "Rainfall-aware AWD", "SS-MPC": "SS-MPC",
         "ORACLE": "Oracle (perfect information)", "SS-MPC#S=1": "SS-MPC, single scenario (S = 1)",
         "SS-MPC#H=3": "SS-MPC, 3-day horizon", "SS-MPC#no-risk-rule": "SS-MPC, without risk rule",
         "RAIN-AWARE (NWP)": "Rainfall-aware AWD (ECMWF)", "SS-MPC (NWP)": "SS-MPC (ECMWF)"}
SCEN = {"S+P=1.5": "Seepage and percolation 1.5 mm/d", "S+P=5": "Seepage and percolation 5 mm/d",
        "eta_app=0.65": "Application efficiency 0.65", "eta_app=0.95": "Application efficiency 0.95",
        "gw=6m (fixed array)": "Groundwater 6 m (array fixed, pump re-matched)", "gw=18m (fixed array)": "Groundwater 18 m (array fixed, pump re-matched)",
        "gw=25m (fixed array)": "Groundwater 25 m (array fixed, pump re-matched)", "pump eta=0.55": "Pump efficiency 0.55",
        "pump eta=0.80": "Pump efficiency 0.80", "pump start x0.5": "Pump start-up threshold × 0.5", "pump start x1.5": "Pump start-up threshold × 1.5",
        "PV x0.6": "PV array × 0.6", "PV x0.8": "PV array × 0.8", "PV x1.2": "PV array × 1.2", "soil Zr=0.3 m": "Root-zone depth 0.3 m",
        "soil Zr=0.8 m": "Root-zone depth 0.8 m", "forecast=climatology": "Climatology instead of forecasts",
        "rain forecast x0.5": "Forecast rainfall × 0.5", "rain forecast x1.5": "Forecast rainfall × 1.5", "base (all years)": "Base case"}
QTYPE = {"decision": "Irrigation decision", "sizing": "System sizing", "knowledge": "Knowledge", "out_of_scope": "Out of scope"}


def r(x, n=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


# ---------------- data
m = pd.read_parquet(ROOT / "datasets/excel/parquet/Master_Dataset_2015_2025__Daily_Master.parquet")
F["days_per_site"] = int(m.groupby("upazila").date.nunique().iloc[0])
F["site_days_total"] = len(m)
flags = pd.read_csv(T / "e01_rain_ref_flags.csv", index_col=0)
sh = (flags.loc["scaled"] / flags.sum()).mul(100)
F["rain_ref_scaled_pct_range"] = [r(sh.min(), 1), r(sh.max(), 1)]
ns = m[m.upazila == "Naogaon Sadar"].set_index("date")
yr = ns.groupby(ns.index.year)[["et0", "et0_openmeteo_era5"]].sum()
F["et0_annual_study_mm"] = r(yr.et0.mean(), 0); F["et0_annual_openmeteo_mm"] = r(yr.et0_openmeteo_era5.mean(), 0)
F["et0_daily_r"] = r(np.corrcoef(ns.et0, ns.et0_openmeteo_era5)[0, 1], 2)
F["et0_annual_diff_pct"] = r(100 * (yr.et0.mean() / yr.et0_openmeteo_era5.mean() - 1), 1)
clim = pd.read_csv(T / "e01_monthly_climatology.csv"); c = clim[clim.site == "Naogaon Sadar"].set_index(clim.columns[0])
F["rain_may_oct_monthly_mm_range"] = [r(c.loc[5:10].rain_chirps_mm.min(), 0), r(c.loc[5:10].rain_chirps_mm.max(), 0)]
F["rain_nov_mar_max_mm"] = r(c.loc[[11, 12, 1, 2, 3]].rain_chirps_mm.max(), 0)
F["et0_jan"], F["et0_peak"], F["et0_peak_month"] = r(c.et0_mm_d.loc[1], 1), r(c.et0_mm_d.max(), 1), int(c.et0_mm_d.idxmax())
F["rs_peak"], F["rs_peak_month"] = r(c.rs_MJ_d.max(), 1), int(c.rs_MJ_d.idxmax())
rsy = ns.rs_power.groupby(ns.index.year).mean()
F["rs_annual_2024_2025"] = r(rsy.loc[[2024, 2025]].mean(), 1); F["rs_annual_rank_2024"] = int(rsy.rank().loc[2024]); F["rs_annual_rank_2025"] = int(rsy.rank().loc[2025])
comp = pd.read_csv(T / "e01_rain_comparison.csv")
pc = comp[comp.pair == "rain_power vs chirps"]; ec = comp[comp.pair == "rain_era5 vs chirps"]
F["power_vs_chirps_r_range"] = [r(pc.monthly_r.min(), 2), r(pc.monthly_r.max(), 2)]
F["era5_vs_chirps_r_range"] = [r(ec.monthly_r.min(), 2), r(ec.monthly_r.max(), 2)]
F["power_vs_chirps_bias_pct"] = {s: r(v, 1) for s, v in zip(pc.site, pc.bias_pct)}
F["era5_vs_chirps_bias_pct"] = {s: r(v, 1) for s, v in zip(ec.site, ec.bias_pct)}
up = pd.read_csv(T / "e01_upazila_rain.csv").set_index("upazila")
F["chirps_annual_mm"] = {s: r(up.annual_mean_mm[s], 0) for s in up.index}
F["chirps_janapr_mm"] = {s: r(up.boro_JanApr_mm[s], 0) for s in up.index}
soil = pd.read_csv(T / "e01_soil.csv", index_col=0)
F["soil_clay_range"] = [r(soil.clay.min(), 1), r(soil.clay.max(), 1)]; F["soil_soc_range"] = [r(soil.soc.min(), 1), r(soil.soc.max(), 1)]
for k in ("theta_wp", "theta_fc", "theta_sat"):
    F[f"soil_{k}_range"] = [r(soil[k].min(), 2), r(soil[k].max(), 2)]
F["soil_sat_vs_porosity_maxdiff"] = r((soil.theta_sat - soil.porosity_bd).abs().max(), 3)
F["plausibility_violations"] = int(pd.read_csv(T / "nb01_plausibility_checks.csv").violations.sum())
xv = json.load(open(ROOT / "datasets/excel/excel_verification.json"))
F["excel_workbooks"] = len(xv["workbook_sha256"]); F["excel_sheets_exact"] = sum(s["excel_roundtrip"] == "exact" for s in xv["sheets"]); F["excel_sheets"] = len(xv["sheets"])

# ---------------- forecasting
sel = json.load(open(ROOT / "models/forecast_selection.json"))
F["selected_family"] = {s: sel[s]["family"] for s in sel}
for s in ("idealised", "operational"):
    v = pd.read_csv(T / f"e02_validation_grid_{s}.csv")
    F[f"val_mean_{s}"] = {t: {fm: r(x, 4) for fm, x in v[v.target == t].groupby("family").val_score.mean().items()} for t in ("occ", "amt", "rs")}
mt = pd.read_csv(T / "e02_forecast_metrics.csv")
rows = []
for s in ("idealised", "operational"):
    for t in ("occ", "amt", "rs"):
        fam = sel[s]["family"][t]
        for k in (1, 3, 7):
            g = mt[(mt.setting == s) & (mt.target == t) & (mt.lead == k) & (mt.model.isin([fam, "clim", "persist"]))]
            for _, x in g.iterrows():
                rows.append({"setting": s, "target": t, "lead": k, "model": x.model,
                             "Brier" if t == "occ" else "RMSE": r(x.brier if t == "occ" else x.rmse, 3),
                             "AUC" if t == "occ" else "MAE": r(x.auc if t == "occ" else x.mae, 3), "skill": r(x.skill_clim, 3)})
fc = pd.DataFrame(rows)
fc.to_csv(TT / "forecast_test_long.csv", index=False)
sk = fc[fc.model.isin([sel["idealised"]["family"]["occ"], sel["idealised"]["family"]["amt"], sel["operational"]["family"]["occ"]]) |
        (fc.model == "ridge") | (fc.model == "rf") | (fc.model == "logit")]
tab = []
for s in ("idealised", "operational"):
    for t, lab in (("occ", "Rain occurrence (Brier skill)"), ("amt", "Rain amount (MSE skill)"), ("rs", "Irradiance (MSE skill)")):
        fam = sel[s]["family"][t]
        g = fc[(fc.setting == s) & (fc.target == t) & (fc.model == fam)].set_index("lead").skill
        tab.append({"Setting": s.capitalize(), "Target": lab, "Selected model": {"rf": "Random forest", "logit": "Logistic", "ridge": "Ridge", "xgb": "XGBoost"}[fam],
                    "Lead 1": g.get(1), "Lead 3": g.get(3), "Lead 7": g.get(7)})
pd.DataFrame(tab).to_csv(TT / "forecast_skill.csv", index=False)
bt = pd.read_csv(T / "e02_lead1_bootstrap.csv")
F["lead1_skill_ci"] = {f"{x.setting}|{x.target}|{x.model}": [r(x["skill_p2.5"], 3), r(x.skill_p50, 3), r(x["skill_p97.5"], 3)] for _, x in bt.iterrows()}
bsel = []
for s in ("idealised", "operational"):
    for t in ("occ", "amt", "rs"):
        fam = sel[s]["family"][t]; x = bt[(bt.setting == s) & (bt.target == t) & (bt.model == fam)].iloc[0]
        bsel.append({"Setting": s.capitalize(), "Target": {"occ": "Rain occurrence", "amt": "Rain amount", "rs": "Irradiance"}[t],
                     "Model": {"rf": "Random forest", "logit": "Logistic", "ridge": "Ridge"}[fam], "Median skill": r(x.skill_p50, 3),
                     "95 % CI": f"[{x['skill_p2.5']:.3f}, {x['skill_p97.5']:.3f}]"})
pd.DataFrame(bsel).to_csv(TT / "forecast_bootstrap.csv", index=False)
nm = mt[mt.setting == "matched_nwp_days"]
F["nwp_matched"] = {f"{x.target}|{x.model}|{int(x.lead)}": r(x.skill_clim, 3) for _, x in nm.iterrows() if x.lead in (1, 3, 7)}
h2 = pd.read_csv(T / "e06_h2_ecmwf_vs_ml.csv")
h2t = h2.assign(**{"Brier (ML, logistic)": h2.brier_ml.round(3), "Brier (ECMWF IFS)": h2.brier_ecmwf.round(3),
                   "Mean difference": h2.mean_diff_ecmwf_minus_ml.round(4),
                   "95 % CI": h2.ci95.map(lambda s: "[" + ", ".join(f"{float(v):.4f}" for v in s.strip("[]").split(",")) + "]")})
h2t.rename(columns={"lead": "Lead (d)", "n_matched": "Matched days"})[["Lead (d)", "Matched days", "Brier (ML, logistic)", "Brier (ECMWF IFS)", "Mean difference", "95 % CI"]].to_csv(TT / "h2.csv", index=False)
fi = pd.read_csv(T / "e02b_feature_importance.csv")
F["importance_top_lead1"] = {f"{s}|{t}": fi[(fi.setting == s) & (fi.target == t) & (fi.lead == 1)].nlargest(3, "importance_mean").feature.tolist() for s in ("idealised", "operational") for t in ("occ", "amt", "rs")}

# ---------------- requirements, sizing, pump
req = pd.read_csv(T / "e03_requirements_all.csv")
med = req[req.strategy == "AWD"].groupby("season")[["rain_mm", "eff_rain_mm", "etc_mm", "perc_mm", "gross_prep_mm", "gross_field_mm", "gross_total_mm"]].median().reindex(SEASONS)
med.round(0).astype(int).reset_index().rename(columns={"season": "Season", "rain_mm": "Rainfall", "eff_rain_mm": "Effective rainfall", "etc_mm": "ETc",
    "perc_mm": "Seepage + percolation", "gross_prep_mm": "Gross land preparation", "gross_field_mm": "Gross field irrigation", "gross_total_mm": "Gross total"}).to_csv(TT / "requirements.csv", index=False)
F["req_median_mm"] = {s: {k: r(v, 0) for k, v in med.loc[s].items()} for s in SEASONS}
F["req_gross_total_range_mm"] = {s: [r(req[(req.strategy == "AWD") & (req.season == s)].gross_total_mm.min(), 0), r(req[(req.strategy == "AWD") & (req.season == s)].gross_total_mm.max(), 0)] for s in SEASONS}
F["balance_err_max_requirements"] = float(req.balance_err_max.abs().max())
sz = pd.read_csv(T / "e03_sizing.csv"); design = json.load(open(ROOT / "models/system_design.json"))
b12 = sz[sz.gw_depth_m == 12.0]
b12[["site", "season", "v_design_m3d", "n_modules", "kwp", "pump_kw", "analytic_kwp", "reliability", "prep_days_needed_median"]].round(2).rename(columns={
    "site": "Site", "season": "Season", "v_design_m3d": "Design volume (m³/d)", "n_modules": "Modules (400 W)", "kwp": "PV array (kWp)", "pump_kw": "Pump input (kW)",
    "analytic_kwp": "Analytical PV (kWp)", "reliability": "Reliability (7-day)", "prep_days_needed_median": "Land-prep days needed"}).to_csv(TT / "sizing.csv", index=False)
F["system_design"] = design
F["sizing_min_reliability"] = r(sz.reliability.min(), 3)
F["sizing_kwp_range_12m"] = [r(b12.kwp.min(), 2), r(b12.kwp.max(), 2)]; F["sizing_modules_range_12m"] = [int(b12.n_modules.min()), int(b12.n_modules.max())]
F["analytic_kwp_range_12m"] = [r(b12.analytic_kwp.min(), 2), r(b12.analytic_kwp.max(), 2)]
F["sizing_by_head_niamatpur_aus"] = {r(h, 0): r(k, 2) for h, k in sz[(sz.site == "Niamatpur") & (sz.season == "Aus")][["gw_depth_m", "kwp"]].values}
F["prep_days_needed_median"] = {f"{x.site}|{x.season}": r(x.prep_days_needed_median, 1) for _, x in b12.iterrows()}
mp = pd.read_csv(T / "e03b_min_operating_power.csv"); hf = pd.read_csv(T / "e03b_head_feasibility.csv")
F["pump_min_power_w"] = {f"{x.site}|{int(x.gw_depth_m)}": r(x.min_operating_power_w, 0) for _, x in mp.iterrows()}
F["pump_infeasible_heads"] = mp[~mp.feasible][["site", "gw_depth_m", "h_static_m", "shutoff_head_m"]].round(1).to_dict("records")
F["pump_no_flow_days"] = {x.site: int(x.no_flow_days) for _, x in hf.iterrows()}
F["pump_energy_ok"] = bool(hf.energy_conservation_ok.all()); F["pump_min_margin_kwh"] = r(-hf.max_draw_minus_pv_kwh.max(), 2)
op = pd.read_csv(T / "e03b_operation_summary.csv")
F["pump_specific_energy_median_range"] = [r(op.specific_energy_kwh_m3.min(), 3), r(op.specific_energy_kwh_m3.max(), 3)]

# ---------------- scheduling
cfg = json.load(open(ROOT / "models/scheduler_config.json")); F["scheduler_chosen"] = cfg["chosen"]
vm = pd.DataFrame(cfg["validation_means"]).set_index("strategy")
F["validation_means"] = {k: {kk: r(vv, 2) for kk, vv in v.items()} for k, v in vm.loc[["AWD", "FIXED", "RAIN-AWARE", "SS-MPC#0"]].iterrows()}
test = pd.read_csv(S / "test_runs.csv")
st = test.groupby(["season", "strategy"])[["pumped_m3", "unmet_demand_mm", "stress_days", "viol_days", "pump_hours", "kwh_per_m3", "solar_util"]].mean()
order = ["FIXED", "AWD", "RAIN-AWARE", "SS-MPC", "ORACLE"]
st = st.reindex(pd.MultiIndex.from_product([SEASONS, order])).reset_index().rename(columns={"level_0": "Season", "level_1": "Strategy"})
st_raw = st.copy(); st["Strategy"] = st.Strategy.map(STRAT)
st.round({"pumped_m3": 0, "unmet_demand_mm": 2, "stress_days": 2, "viol_days": 2, "pump_hours": 1, "kwh_per_m3": 3, "solar_util": 3}).rename(columns={
    "pumped_m3": "Pumped (m³/ha)", "unmet_demand_mm": "Unmet (mm)", "stress_days": "Stress days", "viol_days": "Violation days",
    "pump_hours": "Pump hours", "kwh_per_m3": "kWh/m³", "solar_util": "Solar use"}).to_csv(TT / "test_strategies.csv", index=False)
F["test_means"] = {f"{x.Season}|{x.Strategy}": {k: r(getattr(x, k), 2) for k in ("pumped_m3", "unmet_demand_mm", "viol_days", "stress_days", "pump_hours", "kwh_per_m3", "solar_util")} for x in st_raw.itertuples()}
h3 = pd.read_csv(T / "e06_h3_ssmpc_vs_awd.csv")
h3t = h3.assign(**{"Median Δ (m³/ha)": h3.median_d_pumped_m3.round(0), "Median Δ (%)": h3.median_d_pumped_pct.round(2),
                   "95 % CI Δ (m³/ha)": h3.ci95_d_pumped.map(lambda s: "n/a" if "nan" in s else "[" + ", ".join(f"{float(v):.0f}" for v in s.strip("[]").split(",")) + "]"),
                   "SS-MPC lower": h3.cases_ssmpc_lower.astype(str) + "/" + h3.n_cases.astype(str),
                   "Median Δ unmet (mm)": h3.median_d_unmet_mm.round(2)})
h3t["set"] = h3t.set.map({"test 2024-2025": "Chronological test 2024–2025", "all years 2015-2025 (secondary)": "Retrospective 2015–2025"})
h3t.rename(columns={"set": "Evaluation", "season": "Season", "n_clusters": "Season-years"})[["Evaluation", "Season", "Season-years", "SS-MPC lower", "Median Δ (m³/ha)", "Median Δ (%)", "95 % CI Δ (m³/ha)", "Median Δ unmet (mm)"]].to_csv(TT / "h3.csv", index=False)
F["h3"] = h3.to_dict("records")
al = pd.read_csv(S / "allyears_runs.csv")
F["allyears_means"] = {f"{s}|{g}": r(v, 0) for (s, g), v in al.groupby(["season", "strategy"]).pumped_m3.mean().items()}
F["allyears_oracle_vs_ssmpc_pct"] = {s: r(100 * (al[(al.season == s) & (al.strategy == "ORACLE")].pumped_m3.mean() / al[(al.season == s) & (al.strategy == "SS-MPC")].pumped_m3.mean() - 1), 1) for s in SEASONS}
sv = pd.read_csv(T / "e06_sensitivity_summary.csv")
sv.assign(scenario=sv.scenario.map(SCEN))[["scenario", "median_d_pumped_pct", "median_d_pumped_m3", "median_d_unmet_mm", "ssmpc_mean_unmet_mm", "awd_mean_unmet_mm"]].round(2).rename(columns={
    "scenario": "Scenario", "median_d_pumped_pct": "Median Δ pumped (%)", "median_d_pumped_m3": "Median Δ pumped (m³/ha)", "median_d_unmet_mm": "Median Δ unmet (mm)",
    "ssmpc_mean_unmet_mm": "SS-MPC mean unmet (mm)", "awd_mean_unmet_mm": "AWD mean unmet (mm)"}).to_csv(TT / "sensitivity.csv", index=False)
F["sensitivity"] = {x.scenario: r(x.median_d_pumped_pct, 2) for x in sv.itertuples()}
ab = pd.read_csv(T / "e06_ablation_summary.csv")
ab.assign(strategy=ab.strategy.map(STRAT)).round(3).rename(columns={"strategy": "Variant", "pumped_m3": "Pumped (m³/ha)", "unmet_demand_mm": "Unmet (mm)", "viol_days": "Violation days",
                            "stress_days": "Stress days", "pump_hours": "Pump hours", "kwh_per_m3": "kWh/m³"}).to_csv(TT / "ablation.csv", index=False)
F["ablation"] = ab.set_index("strategy").round(3).to_dict("index")
cap = pd.read_csv(S / "cap_runs.csv")
cs = cap.groupby(["season", "strategy"])[["pumped_m3", "budget_m3", "unmet_demand_mm", "stress_days", "viol_days"]].mean().round(2)
cs.reset_index().assign(strategy=lambda x: x.strategy.map(STRAT)).rename(columns={"season": "Season", "strategy": "Strategy", "pumped_m3": "Pumped (m³/ha)", "budget_m3": "Budget (m³/ha)", "unmet_demand_mm": "Unmet demand (mm)", "stress_days": "Stress days", "viol_days": "Violation days"}).to_csv(TT / "cap.csv", index=False)
F["cap"] = {f"{s}|{g}": v for (s, g), v in cs.to_dict("index").items()}
nwr = pd.read_csv(S / "test_nwp_runs.csv")
F["nwp_arm_means"] = {f"{s}|{g}": r(v, 0) for (s, g), v in nwr.groupby(["season", "strategy"]).pumped_m3.mean().items()}
H = json.load(open(T / "e06_hypotheses.json"))
F["conservation_test"] = H["conservation_test"]
F["H_supported"] = {k: H[k].get("supported", H[k].get("supported_all_leads")) for k in ("H1", "H2", "H4", "H5")}

# ---------------- LLM
F["llm"] = {k: H["H5"][k] for k in ("n_runs", "numeric_unit_consistency", "citation_correctness", "factual_accuracy", "regenerated_share", "flagged_after_regeneration", "llm_config")}
lb = pd.read_csv(T / "e06_h5_llm_by_type.csv")
lb.assign(type=lb.type.map(QTYPE), lang=lb.lang.map({"en": "English", "bn": "Bangla"})).round(3).rename(columns={"type": "Question type", "lang": "Language", "n": "n", "accuracy": "Accuracy", "numeric_ok": "Numeric-unit OK",
                            "citation_ok": "Citation OK", "regenerated": "Regenerated", "latency_median_s": "Median latency (s)", "latency_p90_s": "P90 latency (s)"}).to_csv(TT / "llm.csv", index=False)
runs = pd.read_json(ROOT / "results/llm/runs.jsonl", lines=True)
F["llm_latency_median_s"] = r(runs.seconds.median(), 1); F["llm_latency_max_s"] = r(runs.seconds.max(), 1)
F["llm_tool_use_by_type"] = {t: r(g.tool_calls.apply(lambda x: len(x) > 0).mean(), 2) for t, g in runs.groupby("type")}

# XGBoost grid detail (selection-rule discussion) and Boro saving relative to the fixed schedule
for s_ in ("idealised", "operational"):
    v = pd.read_csv(T / f"e02_validation_grid_{s_}.csv"); g = v[v.family == "xgb"].groupby(["target", "hp"]).val_score.mean()
    F[f"xgb_grid_{s_}"] = {f"{t}|{h}": r(x, 4) for (t, h), x in g.items()}
F["boro_allyears_ssmpc_vs_fixed_pct"] = r(100 * (1 - F["allyears_means"]["Boro|SS-MPC"] / F["allyears_means"]["Boro|FIXED"]), 1)
F["bootstrap_resamples"] = {"forecast_lead1": 2000, "e06_cluster_and_block": 5000}
F["site_season_years"] = 4 * 3 * 11
# --- independent-review additions: non-inferiority (mean-based), LLM conditional metrics, loss components
ni = pd.read_csv(T / "e06_h3_noninferiority_mean.csv")
F["ni_mean"] = {f"{x.set}|{x.season}": {"mean": r(x.mean_d_unmet_mm, 3), "upper95": r(x.one_sided_95_upper_mm, 3), "worse_cases": int(x.cases_ssmpc_worse_gt_0_1mm), "max": r(x.max_d_unmet_mm, 2)} for x in ni.itertuples()}
ni.assign(set=ni.set.map({"test 2024-2025": "Chronological test 2024–2025", "retrospective 2015-2025": "Retrospective 2015–2025"})).rename(columns={
    "set": "Evaluation", "season": "Season", "n_cases": "Site-seasons", "n_clusters": "Season-years", "mean_d_unmet_mm": "Mean Δ unmet (mm)",
    "one_sided_95_upper_mm": "One-sided 95 % upper bound (mm)", "cases_ssmpc_worse_gt_0_1mm": "Cases SS-MPC worse by > 0.1 mm",
    "max_d_unmet_mm": "Largest Δ (mm)"})[["Evaluation", "Season", "Site-seasons", "Season-years", "Mean Δ unmet (mm)", "One-sided 95 % upper bound (mm)",
    "Cases SS-MPC worse by > 0.1 mm", "Largest Δ (mm)"]].round(3).fillna("n/a").to_csv(TT / "noninferiority.csv", index=False)
cm = H["H5"]["conditional_metrics"]; F["llm_conditional"] = cm
pd.DataFrame([
    {"Metric": "Factual accuracy (all answers)", "Definition": "answer matches engine output or gold answer", "Result": f"{cm['factually_correct']}/48 ({100*cm['factually_correct']/48:.1f} %)"},
    {"Metric": "Numeric-unit consistency (registered)", "Definition": "no unsupported quantity; answers without quantities count as consistent", "Result": f"{48-cm['numeric_failures']}/48 ({100*(48-cm['numeric_failures'])/48:.1f} %)"},
    {"Metric": "Numeric-unit consistency (answers with quantities)", "Definition": "same check, restricted to answers stating at least one quantity", "Result": f"{cm['numeric_ok_among_those']}/{cm['answers_with_quantities']} ({100*cm['numeric_ok_among_those']/cm['answers_with_quantities']:.1f} %)"},
    {"Metric": "Citation correctness (registered)", "Definition": "no cited document that was not retrieved; answers without citations count as correct", "Result": f"{48-cm['citation_failures']}/48 ({100*(48-cm['citation_failures'])/48:.1f} %)"},
    {"Metric": "Citation correctness (answers with citations)", "Definition": "same check, restricted to answers containing a citation", "Result": f"{cm['citation_ok_among_those']}/{cm['answers_with_citations']}"},
    {"Metric": "Out-of-scope refusal", "Definition": "declined without quantities", "Result": f"{cm['out_of_scope_refusals']}/{cm['out_of_scope_n']} ({100*cm['out_of_scope_refusals']/cm['out_of_scope_n']:.1f} %)"},
    {"Metric": "Answers flagged after regeneration", "Definition": "numeric or citation check failed on the delivered answer", "Result": f"{cm['numeric_failures']} numeric + {cm['citation_failures']} citation = {cm['numeric_failures']+cm['citation_failures']}"},
]).to_csv(TT / "llm_metrics.csv", index=False)
for lab, f in (("allyears", S / "allyears_runs.csv"), ("test", S / "test_runs.csv")):
    a = pd.read_csv(f); b = a[(a.season == "Boro") & a.strategy.isin(["AWD", "SS-MPC"])].groupby("strategy")[["perc_mm", "runoff_mm", "eta_mm", "irrig_net_mm"]].mean()
    F[f"boro_losses_{lab}"] = {k: {kk: r(vv, 1) for kk, vv in v.items()} for k, v in b.to_dict("index").items()}
from solarintel.pump import Pump  # noqa: E402
F["rematched_pump_shutoff_25m"] = r(Pump(q_bep_m3h=78.2, h_static_m=28.0).h0, 1)          # 1.3 x (28 + 2) m
F["llm_answers_without_quantities"] = 48 - H["H5"]["conditional_metrics"]["answers_with_quantities"]
F["boro_allyears_net_irrig_diff_mm"] = r(F["boro_losses_allyears"]["AWD"]["irrig_net_mm"] - F["boro_losses_allyears"]["SS-MPC"]["irrig_net_mm"], 1)
F["boro_allyears_perc_diff_mm"] = r(F["boro_losses_allyears"]["AWD"]["perc_mm"] - F["boro_losses_allyears"]["SS-MPC"]["perc_mm"], 1)
F["references"] = {"candidates": 60, "verified": 59, "doi": 54, "arxiv": 5, "cited_records": 50, "cited_web": 9, "cited_total": 59}
json.dump(F, open(ROOT / "thesis" / "facts.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
print(json.dumps({k: F[k] for k in list(F)[:40]}, indent=0, ensure_ascii=False, default=str)[:6000])
