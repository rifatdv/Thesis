"""Stage 10: pre-registered hypothesis tests H1-H5 (research/PROTOCOL.md §3) and summary analyses.
Inputs: results/forecast (test predictions, NWP), results/scheduling (runs), results/llm/runs.jsonl.
Sections whose inputs are not yet available are skipped and listed in e06_hypotheses.json ("pending").
Outputs: results/tables/e06_*.csv and results/tables/e06_hypotheses.json. alpha = 0.05, two-sided 95 % CIs.
Equivalence is never inferred from non-significance."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
F, S, L, T = (ROOT / "results" / x for x in ("forecast", "scheduling", "llm", "tables"))
SEED, NB = 20261124, 5000
rng = np.random.default_rng(SEED)
H, pending = {}, []


def ci(x):
    return [float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))]


# ---------------------------------------------------------------- H1, H2 (forecasting)
boot = pd.read_csv(T / "e02_lead1_bootstrap.csv")
sel = json.load(open(ROOT / "models" / "forecast_selection.json"))
fi, fo = sel["idealised"]["family"]["occ"], sel["operational"]["family"]["occ"]
bi = boot[(boot.setting == "idealised") & (boot.target == "occ") & (boot.model == fi)].iloc[0]
bo = boot[(boot.setting == "operational") & (boot.target == "occ") & (boot.model == fo)].iloc[0]
H["H1"] = {"statement": "Idealised validation-selected model has Brier skill > 0 vs climatology, rain occurrence, lead 1, test",
           "model": fi, "brier_skill_median": bi.skill_p50, "ci95": [bi["skill_p2.5"], bi["skill_p97.5"]],
           "supported": bool(bi["skill_p2.5"] > 0),
           "operational_model": fo, "operational_skill_median": bo.skill_p50, "operational_ci95": [bo["skill_p2.5"], bo["skill_p97.5"]],
           "note": "calendar-month block bootstrap, 2000 resamples (e02)"}

op = pd.read_pickle(F / "test_preds_operational.pkl")
nwp = pd.read_pickle(F / "test_nwp.pkl")
rows = []
for k in (1, 2, 3):
    a = op[(op.target == "occ") & (op.model == fo) & (op.lead == k)][["site", "target_date", "pred", "obs"]]
    e = nwp[(nwp.target == "occ") & (nwp.model == "ecmwf_ifs025") & (nwp.lead == k)][["site", "target_date", "pred", "obs"]]
    m = a.merge(e, on=["site", "target_date"], suffixes=("_ml", "_ec"))
    assert (m.obs_ml == m.obs_ec).all()
    m["d"] = (m.pred_ec - m.obs_ec) ** 2 - (m.pred_ml - m.obs_ml) ** 2          # < 0: ECMWF better
    m["blk"] = pd.to_datetime(m.target_date).dt.to_period("M")
    g = m.groupby("blk").d.agg(["sum", "count"])
    bs = [g.iloc[i]["sum"].sum() / g.iloc[i]["count"].sum() for i in (rng.integers(0, len(g), len(g)) for _ in range(NB))]
    clim = m.obs_ml.mean()
    rows.append({"lead": k, "n_matched": len(m), "brier_ml": float(((m.pred_ml - m.obs_ml) ** 2).mean()),
                 "brier_ecmwf": float(((m.pred_ec - m.obs_ec) ** 2).mean()), "mean_diff_ecmwf_minus_ml": float(m.d.mean()),
                 "ci95": ci(bs), "ecmwf_better_significant": bool(ci(bs)[1] < 0)})
h2 = pd.DataFrame(rows); h2.to_csv(T / "e06_h2_ecmwf_vs_ml.csv", index=False)
H["H2"] = {"statement": "Archived ECMWF IFS has higher Brier skill than operational-latency ML, rain occurrence, leads 1-3 (matched days)",
           "per_lead": rows, "supported_all_leads": bool(h2.ecmwf_better_significant.all()),
           "note": "paired Brier difference, calendar-month block bootstrap 5000; ECMWF occurrence = deterministic (>=1 mm) as 0/1 probability"}

# ---------------------------------------------------------------- H3, H4 (scheduling)
def paired(df, a="SS-MPC", b="AWD"):
    p = df.pivot_table(index=["site", "season", "year"], columns="strategy", values=["pumped_m3", "unmet_demand_mm"])
    out = pd.DataFrame({"d_pumped_m3": p["pumped_m3"][a] - p["pumped_m3"][b],
                        "d_unmet_mm": p["unmet_demand_mm"][a] - p["unmet_demand_mm"][b],
                        "awd_pumped_m3": p["pumped_m3"][b]}).reset_index()
    out["d_pumped_pct"] = 100 * out.d_pumped_m3 / out.awd_pumped_m3
    return out


def cluster_ci(d, col, stat=np.median):
    groups = [g[col].to_numpy() for _, g in d.groupby("year")]          # cluster = season-year (within a season)
    if len(groups) < 3:
        return float(stat(d[col])), [float("nan"), float("nan")], len(groups)
    bs = [stat(np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])) for _ in range(NB)]
    return float(stat(d[col])), ci(bs), len(groups)


def h3_table(df, label):
    rows = []
    for sn, g in paired(df).groupby("season"):
        md, mci, ncl = cluster_ci(g, "d_pumped_m3")
        mu, uci, _ = cluster_ci(g, "d_unmet_mm")
        rows.append({"set": label, "season": sn, "n_cases": len(g), "n_clusters": ncl,
                     "median_d_pumped_m3": md, "ci95_d_pumped": mci, "median_d_pumped_pct": float(g.d_pumped_pct.median()),
                     "cases_ssmpc_lower": int((g.d_pumped_m3 < 0).sum()),
                     "median_d_unmet_mm": mu, "ci95_d_unmet": uci,
                     "reduction_significant": bool(mci[1] < 0) if ncl >= 3 else None,
                     "noninferior_5mm": bool(uci[1] <= 5.0) if ncl >= 3 else None})
    return rows


test = pd.read_csv(S / "test_runs.csv")
h3 = h3_table(test, "test 2024-2025")
if (S / "allyears_runs.csv").exists():
    h3 += h3_table(pd.read_csv(S / "allyears_runs.csv"), "all years 2015-2025 (secondary)")
else:
    pending.append("H3 all-years secondary analysis (allyears_runs.csv)")
pd.DataFrame(h3).to_csv(T / "e06_h3_ssmpc_vs_awd.csv", index=False)


# Supplementary non-inferiority analysis (independent review, item 5): the registered CI of the MEDIAN unmet-demand
# difference is degenerate when most differences are exactly zero, so the one-sided 95 % upper bound of the MEAN
# difference (cluster bootstrap over season-years, 5000 resamples) is reported against the registered 5 mm margin.
def ni_rows(df, label):
    p = df.pivot_table(index=["site", "season", "year"], columns="strategy", values="unmet_demand_mm")
    d = (p["SS-MPC"] - p["AWD"]).reset_index(name="d"); out = []
    for sn, g in d.groupby("season"):
        groups = [x.d.to_numpy() for _, x in g.groupby("year")]
        up = float(np.percentile([np.mean(np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])) for _ in range(NB)], 95)) if len(groups) >= 3 else float("nan")
        out.append({"set": label, "season": sn, "n_cases": len(g), "n_clusters": len(groups), "mean_d_unmet_mm": float(g.d.mean()),
                    "one_sided_95_upper_mm": up, "cases_ssmpc_worse_gt_0_1mm": int((g.d > 0.1).sum()), "max_d_unmet_mm": float(g.d.max()),
                    "margin_mm": 5.0, "within_margin": (bool(up <= 5.0) if np.isfinite(up) else None)})
    return out


ni = ni_rows(test, "test 2024-2025")
if (S / "allyears_runs.csv").exists():
    ni += ni_rows(pd.read_csv(S / "allyears_runs.csv"), "retrospective 2015-2025")
pd.DataFrame(ni).to_csv(T / "e06_h3_noninferiority_mean.csv", index=False)
H["H3"] = {"statement": "Per season, SS-MPC seasonal pumping < conventional AWD (CI of median paired difference < 0, cluster bootstrap by season-year) and unmet demand not higher by > 5 mm",
           "results": h3,
           "limitation": "The frozen test has 2 season-years per season, so the cluster bootstrap is not defined (n_clusters < 3); the test result is reported descriptively and the 11-season-year secondary evaluation carries the inference."}

sens_files = sorted((S / "sens").glob("*.csv")) if (S / "sens").exists() else []
if sens_files:
    sens = pd.concat([pd.read_csv(f) for f in sens_files], ignore_index=True)
    rows = []
    base = pd.read_csv(S / "allyears_runs.csv") if (S / "allyears_runs.csv").exists() else None
    groups = list(sens.groupby("scenario")) + ([("base (all years)", base[base.strategy.isin(["AWD", "SS-MPC"])])] if base is not None else [])
    for sc, g in groups:
        pr = paired(g)
        rows.append({"scenario": sc, "n_cases": len(pr), "median_d_pumped_pct": float(pr.d_pumped_pct.median()),
                     "median_d_pumped_m3": float(pr.d_pumped_m3.median()), "median_d_unmet_mm": float(pr.d_unmet_mm.median()),
                     "ssmpc_mean_unmet_mm": float(g[g.strategy == "SS-MPC"].unmet_demand_mm.mean()),
                     "awd_mean_unmet_mm": float(g[g.strategy == "AWD"].unmet_demand_mm.mean())})
    sv = pd.DataFrame(rows); sv.to_csv(T / "e06_sensitivity_summary.csv", index=False)
    pv = sv[sv.scenario.str.startswith("PV") | sv.scenario.str.startswith("base")]
    H["H4"] = {"statement": "SS-MPC's advantage over AWD shrinks when the PV array is undersized",
               "pv_scenarios": pv.to_dict("records"),
               "supported": (bool(pv.set_index("scenario").median_d_pumped_pct.get("PV x0.6", np.nan) > pv.set_index("scenario").median_d_pumped_pct.get("base (all years)", np.nan))
                             if {"PV x0.6", "base (all years)"} <= set(pv.scenario) else None),
               "note": "advantage = negative median paired % difference in pumped volume; 'shrinks' = closer to zero"}
    if len(sens_files) < 19:
        pending.append(f"sensitivity: {len(sens_files)}/19 scenarios available")
else:
    pending.append("H4 / sensitivity (results/scheduling/sens/*.csv)")

if (S / "ablation_runs.csv").exists():
    ab = pd.read_csv(S / "ablation_runs.csv")
    ab.groupby("strategy")[["pumped_m3", "unmet_demand_mm", "viol_days", "stress_days", "pump_hours", "kwh_per_m3"]].mean().round(3) \
      .to_csv(T / "e06_ablation_summary.csv")
else:
    pending.append("ablation (ablation_runs.csv)")

# strategy summary (test) incl. water/energy efficiency and conservation checks
summ = test.groupby(["season", "strategy"])[["pumped_m3", "unmet_demand_mm", "stress_days", "viol_days", "pump_hours", "energy_kwh",
                                             "kwh_per_m3", "solar_util", "reliability", "capacity_violation_m3", "balance_err_max"]].mean()
summ.round(4).to_csv(T / "e06_strategy_summary_test.csv")
cons = {"max_abs_water_balance_residual_mm": float(test.balance_err_max.abs().max()),
        "max_capacity_violation_m3": float(test.capacity_violation_m3.max()),
        "energy_used_le_pv_all": bool((test.energy_kwh <= test.pv_kwh + 1e-9).all())}
H["conservation_test"] = cons
nwpr = S / "test_nwp_runs.csv"
if nwpr.exists():
    fv = pd.concat([test[test.strategy.isin(["SS-MPC", "ORACLE", "AWD", "RAIN-AWARE"])], pd.read_csv(nwpr)])
    fv.groupby(["season", "strategy"])[["pumped_m3", "unmet_demand_mm", "viol_days"]].mean().round(2).to_csv(T / "e06_forecast_value_test.csv")

# ---------------------------------------------------------------- H5 (LLM)
if (L / "runs.jsonl").exists():
    r = pd.read_json(L / "runs.jsonl", lines=True)
    r["numeric_ok"] = r.check.apply(lambda c: bool(c["numeric_ok"])); r["citation_ok"] = r.check.apply(lambda c: bool(c["citation_ok"]))
    num, cit = r.numeric_ok.mean(), r.citation_ok.mean()
    by = r.groupby(["type", "lang"]).agg(n=("qid", "size"), accuracy=("correct", "mean"), numeric_ok=("numeric_ok", "mean"),
                                         citation_ok=("citation_ok", "mean"), regenerated=("regenerated", "mean"),
                                         latency_median_s=("seconds", "median"), latency_p90_s=("seconds", lambda x: x.quantile(0.9)))
    by.round(3).to_csv(T / "e06_h5_llm_by_type.csv")
    nq = r.check.apply(lambda c: c["n_quantities"]); nc = r.check.apply(lambda c: len(c["cited"]))
    cond = {"answers_with_quantities": int((nq > 0).sum()), "numeric_ok_among_those": int(((nq > 0) & r.numeric_ok).sum()),
            "answers_with_citations": int((nc > 0).sum()), "citation_ok_among_those": int(((nc > 0) & r.citation_ok).sum()),
            "numeric_failures": int((~r.numeric_ok).sum()), "citation_failures": int((~r.citation_ok).sum()),
            "out_of_scope_refusals": int(r[r.type == "out_of_scope"].correct.sum()), "out_of_scope_n": int((r.type == "out_of_scope").sum()),
            "factually_correct": int(r.correct.sum())}
    H["H5"] = {"conditional_metrics": cond, "statement": ">= 95 % numeric-unit consistency and >= 90 % citation correctness on the bilingual test set",
               "n_runs": len(r), "numeric_unit_consistency": num, "citation_correctness": cit,
               "factual_accuracy": float(r.correct.mean()), "regenerated_share": float(r.regenerated.mean()),
               "flagged_after_regeneration": int((~r.numeric_ok | ~r.citation_ok).sum()),
               "supported": bool(num >= 0.95 and cit >= 0.90), "llm_config": r.llm_config.iloc[0],
               "note": "automatic evaluation (no expert review); flagged answers remain flagged in the record - the validator detects but the single regeneration did not always repair them"}
else:
    pending.append("H5 (results/llm/runs.jsonl)")

H["pending"] = pending
json.dump(H, open(T / "e06_hypotheses.json", "w"), indent=1, default=str)
for k in ("H1", "H2", "H3", "H4", "H5"):
    if k in H:
        print(k, "->", {kk: H[k][kk] for kk in H[k] if kk in ("supported", "supported_all_leads", "brier_skill_median", "ci95", "numeric_unit_consistency", "citation_correctness")})
print(pd.DataFrame(h3).to_string(index=False)); print("conservation:", cons); print("pending:", pending)
