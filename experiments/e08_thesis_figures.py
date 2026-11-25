"""Stage 11b: result figures for Chapter 5, drawn only from verified result tables (no experiment is re-run).
Design rules: fixed categorical order (colour follows the entity in every figure), one y-axis per panel, thin
marks, recessive grid, legend for >= 2 series, off-scale values pinned at the axis limit with their value printed
(never hidden). Palette validated for CVD separation (dataviz validator, light surface); every figure has a
numeric table in the thesis. Output: results/figures/r5_*.png (300 dpi) + .svg"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
T, S, F = ROOT / "results" / "tables", ROOT / "results" / "scheduling", ROOT / "results" / "figures"
PAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]          # validated categorical slots 1-5
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#e4e3df"
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"], "font.size": 9,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False, "lines.linewidth": 1.5})


def save(fig, name):
    fig.tight_layout(); fig.savefig(F / f"{name}.png", dpi=300); fig.savefig(F / f"{name}.svg"); plt.close(fig)


sel = json.load(open(ROOT / "models" / "forecast_selection.json"))
mt = pd.read_csv(T / "e02_forecast_metrics.csv")
NAME = {"rf": "random forest", "logit": "logistic", "ridge": "ridge", "xgb": "XGBoost"}

# ---------------- r5_forecast_skill: skill vs climatology by lead, three targets
fig, axs = plt.subplots(1, 3, figsize=(10, 3.4))
LO = -1.5
SYM = {"o": "●", "s": "■", "^": "▲", "v": "▼"}
for ax, (t, title) in zip(axs, [("occ", "(a) Rain occurrence (Brier skill)"), ("amt", "(b) Rain amount (MSE skill)"), ("rs", "(c) Irradiance (MSE skill)")]):
    title = title + "\n" + f"selected: idealised {NAME[sel['idealised']['family'][t]]}, operational {NAME[sel['operational']['family'][t]]}"
    series = [("Idealised ML (validation-selected)", mt[(mt.setting == "idealised") & (mt.target == t) & (mt.model == sel["idealised"]["family"][t])], PAL[0], "o", "-"),
              ("Operational ML (validation-selected)", mt[(mt.setting == "operational") & (mt.target == t) & (mt.model == sel["operational"]["family"][t])], PAL[1], "s", "-"),
              ("ECMWF IFS (matched days)", mt[(mt.setting == "matched_nwp_days") & (mt.target == t) & (mt.model == "ecmwf_ifs025")], PAL[2], "^", "--"),
              ("GFS (matched days)", mt[(mt.setting == "matched_nwp_days") & (mt.target == t) & (mt.model == "gfs_seamless")], PAL[3], "v", "--")]
    for si, (lab, g, col, mk, ls) in enumerate(series):
        g = g.sort_values("lead"); y = g.skill_clim.to_numpy(); yc = np.maximum(y, LO)
        ax.plot(g.lead, yc, ls=ls, marker=mk, ms=5, color=col, label=lab, mec="white", mew=0.6)
        for x, v in zip(g.lead, y):
            if v < LO:
                ax.annotate(f"{SYM[mk]} {v:.2f}", (x, LO), xytext=(0, 7 + 10 * (si - 2)), textcoords="offset points", ha="center", fontsize=7, color=INK)
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_ylim(LO - 0.1, 0.45); ax.set_xticks(range(1, 8)); ax.set_xlabel("Lead time (days)"); ax.set_title(title, fontsize=9, color=INK)
axs[0].set_ylabel("Skill relative to climatology")
h, l = axs[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=4, fontsize=8, bbox_to_anchor=(0.5, -0.02))
fig.subplots_adjust(bottom=0.25)
fig.tight_layout(rect=(0, 0.08, 1, 1)); fig.savefig(F / "r5_forecast_skill.png", dpi=300); fig.savefig(F / "r5_forecast_skill.svg"); plt.close(fig)

# ---------------- r5_importance: lead-1 permutation importance, top 8, one series per panel
fi = pd.read_csv(T / "e02b_feature_importance.csv")
fig, axs = plt.subplots(1, 4, figsize=(11, 3.3))
for ax, (s, t, title) in zip(axs, [("idealised", "occ", "(a) Idealised, rain occurrence"), ("operational", "occ", "(b) Operational, rain occurrence"),
                                   ("idealised", "rs", "(c) Idealised, irradiance"), ("operational", "rs", "(d) Operational, irradiance")]):
    g = fi[(fi.setting == s) & (fi.target == t) & (fi.lead == 1)].nlargest(8, "importance_mean")[::-1]
    ax.barh(g.feature, g.importance_mean, xerr=g.importance_std, color=PAL[0], height=0.6, error_kw=dict(ecolor=MUTED, lw=0.8))
    ax.set_title(f"{title}\n({NAME[g.family.iloc[0]]})", fontsize=8.5, color=INK); ax.tick_params(axis="y", labelsize=7.5)
    ax.set_xlabel("Score increase when permuted" if t == "occ" else "MSE increase when permuted", fontsize=7.5)
save(fig, "r5_importance")

# ---------------- r5_test_strategies: mean seasonal pumping by strategy (test 2024-2025)
test = pd.read_csv(S / "test_runs.csv")
order = ["FIXED", "AWD", "RAIN-AWARE", "SS-MPC", "ORACLE"]
lab = {"FIXED": "Fixed schedule", "AWD": "Conventional AWD", "RAIN-AWARE": "Rainfall-aware", "SS-MPC": "SS-MPC (proposed)", "ORACLE": "Oracle (bound)"}
fig, ax = plt.subplots(figsize=(8.5, 3.4))
w = 0.16
for i, st in enumerate(order):
    v = test[test.strategy == st].groupby("season").pumped_m3.mean().reindex(["Aus", "Aman", "Boro"])
    bars = ax.bar(np.arange(3) + (i - 2) * (w + 0.01), v.values, w, color=PAL[i], label=lab[st], edgecolor="white", linewidth=0.6)
ax.set_xticks(range(3), ["Aus", "Aman", "Boro"]); ax.set_ylabel("Seasonal pumped volume (m³ ha⁻¹)")
ax.legend(ncol=5, fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.12))
ax.set_title("Mean of 4 sites × 2 test years (2024–2025)", fontsize=8.5, color=MUTED)
save(fig, "r5_test_strategies")

# ---------------- r5_allyears_diff: paired % difference SS-MPC vs AWD by season, all years
al = pd.read_csv(S / "allyears_runs.csv")
p = al.pivot_table(index=["site", "season", "year"], columns="strategy", values="pumped_m3")
d = (100 * (p["SS-MPC"] - p["AWD"]) / p["AWD"]).rename("d").reset_index()
fig, ax = plt.subplots(figsize=(7.5, 3.4))
rng = np.random.default_rng(1)
SEAS = [("Aus", PAL[1]), ("Aman", PAL[2]), ("Boro", PAL[0])]
for i, (sn, col) in enumerate(SEAS):
    g = d[d.season == sn].d.to_numpy()
    ax.scatter(i + rng.uniform(-0.18, 0.18, len(g)), g, s=16, color=col, alpha=0.85, edgecolor="white", linewidth=0.4, label=sn)
    med = np.median(g); ax.plot([i - 0.28, i + 0.28], [med, med], color=INK, lw=1.6)
    ax.annotate(f"median {med:.1f} %\n{(g < 0).sum()}/{len(g)} lower", (i + 0.3, med), fontsize=7.5, color=INK, va="center")
ax.axhline(0, color=MUTED, lw=0.8); ax.set_xticks(range(3), [s for s, _ in SEAS]); ax.set_xlim(-0.5, 2.9)
ax.set_ylabel("SS-MPC minus AWD pumped volume (%)"); ax.set_xlabel("Season (44 site-years each, 2015–2025)")
save(fig, "r5_allyears_diff")

# ---------------- r5_sensitivity: median paired difference per scenario
sv = pd.read_csv(T / "e06_sensitivity_summary.csv").sort_values("median_d_pumped_pct", ascending=False)
READ = {"S+P=1.5": "Seepage + percolation 1.5 mm/d", "S+P=5": "Seepage + percolation 5 mm/d", "eta_app=0.65": "Application efficiency 0.65",
        "eta_app=0.95": "Application efficiency 0.95", "gw=6m (fixed array)": "Groundwater 6 m (pump re-matched)", "gw=18m (fixed array)": "Groundwater 18 m (pump re-matched)",
        "gw=25m (fixed array)": "Groundwater 25 m (pump re-matched)", "pump eta=0.55": "Pump efficiency 0.55", "pump eta=0.80": "Pump efficiency 0.80",
        "pump start x0.5": "Pump start-up threshold ×0.5", "pump start x1.5": "Pump start-up threshold ×1.5", "PV x0.6": "PV array ×0.6",
        "PV x0.8": "PV array ×0.8", "PV x1.2": "PV array ×1.2", "soil Zr=0.3 m": "Root zone 0.3 m", "soil Zr=0.8 m": "Root zone 0.8 m",
        "forecast=climatology": "Climatology instead of forecasts", "rain forecast x0.5": "Rain forecast ×0.5", "rain forecast x1.5": "Rain forecast ×1.5",
        "base (all years)": "Base case (all years)"}
sv["scenario"] = sv.scenario.map(READ)
fig, ax = plt.subplots(figsize=(7.5, 5.2))
cols = [PAL[1] if s.startswith("Base") else PAL[0] for s in sv.scenario]
ax.barh(sv.scenario, sv.median_d_pumped_pct, color=cols, height=0.62)
for y, v in enumerate(sv.median_d_pumped_pct):
    ax.annotate(f"{v:.2f}", (v, y), xytext=(-3 if v < 0 else 3, 0), textcoords="offset points", ha="right" if v < 0 else "left", va="center", fontsize=7, color=INK)
ax.axvline(0, color=INK, lw=0.8); ax.set_xlabel("Median paired difference SS-MPC − AWD in pumped volume (%), 132 site-season-years")
ax.tick_params(axis="y", labelsize=8)
save(fig, "r5_sensitivity")

# ---------------- r5_llm: accuracy / numeric-unit / citation by question type and language
lb = pd.read_csv(T / "e06_h5_llm_by_type.csv")
fig, axs = plt.subplots(1, 2, figsize=(9.5, 3.3), sharey=True)
mets = [("accuracy", "Factual accuracy"), ("numeric_ok", "Numeric-unit consistent"), ("citation_ok", "Citation correct")]
types = ["decision", "sizing", "knowledge", "out_of_scope"]
for ax, (lang, title) in zip(axs, [("en", "(a) English"), ("bn", "(b) Bangla")]):
    g = lb[lb.lang == lang].set_index("type").reindex(types)
    for i, (m, ml) in enumerate(mets):
        xs = np.arange(4) + (i - 1) * 0.26
        ax.bar(xs, g[m].values, 0.24, color=PAL[i], label=ml, edgecolor="white", linewidth=0.6)
        for x, v in zip(xs, g[m].values):
            if v == 0:
                ax.annotate("0", (x, 0), xytext=(0, 2), textcoords="offset points", ha="center", fontsize=7.5, color=INK)
    ax.set_xticks(range(4), ["Decision\n(n=12)", "Sizing\n(n=4)", "Knowledge\n(n=4)", "Out of scope\n(n=4)"], fontsize=8)
    ax.axhline(0.95, color=MUTED, ls=":", lw=1); ax.set_ylim(0, 1.08); ax.set_title(title, fontsize=9, color=INK)
axs[0].set_ylabel("Share of answers")
h, l = axs[0].get_legend_handles_labels()
h.append(plt.Line2D([], [], color=MUTED, ls=":", lw=1)); l.append("95 % numeric-unit target (H5)")
fig.legend(h, l, loc="lower center", ncol=4, fontsize=8)
fig.tight_layout(rect=(0, 0.07, 1, 1)); fig.savefig(F / "r5_llm.png", dpi=300); fig.savefig(F / "r5_llm.svg"); plt.close(fig)
print("Chapter 5 figures written")
