"""E03: result tables and figures from E02 outputs (no new simulation except the explanation audit)."""
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.config import Params  # noqa: E402
from solarintel.explain import Decision, check_numbers, explain  # noqa: E402
from solarintel.plotstyle import COLORS, style  # noqa: E402

T, F = ROOT / "results" / "tables", ROOT / "results" / "figures"
style()
SEAS = ["Aus", "Aman", "Boro"]
STRATS = ["CF", "FI", "AWD", "AWD-R", "SA-MPC", "ORACLE"]
main = pd.read_csv(T / "e02_main.csv")
main["pumped_m3_ha"] = main.pumped_m3 / 1.0  # 1 ha reference area


def miqr(x):
    q = np.percentile(x, [25, 50, 75])
    return f"{q[1]:.0f} [{q[0]:.0f}–{q[2]:.0f}]"


# ---- Table: main comparison summary
rows = []
for s in SEAS:
    for st in STRATS:
        d = main[(main.season == s) & (main.strategy == st)]
        rows.append({"Season": s, "Strategy": st, "Pumped (m3/ha)": miqr(d.pumped_m3),
                     "Field irrig. (mm)": miqr(d.pumped_field_m3 / 10), "Energy (kWh)": miqr(d.energy_kwh),
                     "Solar util. (%)": f"{100 * d.solar_util.median():.0f}", "Viol. days": miqr(d.viol_days),
                     "ET deficit (mm)": f"{d.et_deficit_mm.median():.1f}", "S+P (mm)": miqr(d.sp_mm),
                     "Runoff (mm)": miqr(d.runoff_mm), "Pump days": miqr(d.pump_days)})
pd.DataFrame(rows).to_csv(T / "e03_main_summary.csv", index=False)

# ---- Table: water requirement components (unconstrained AWD and CF)
req = pd.read_csv(T / "e02_requirement_unconstrained.csv")
rr = req.groupby(["season", "strategy"])[["rain_mm", "etc_mm", "sp_mm", "runoff_mm", "pumped_prep_m3",
                                          "pumped_field_m3", "pumped_mm"]].median()
rr["prep_mm_gross"] = rr.pumped_prep_m3 / 10
rr["field_mm_gross"] = rr.pumped_field_m3 / 10
rr.round(1).to_csv(T / "e03_requirement.csv")

# ---- Figure: strategy comparison (pumped volume and violation days), per season
fig, ax = plt.subplots(2, 3, figsize=(10, 5.2), sharex=True)
rng = np.random.default_rng(1)
for c, s in enumerate(SEAS):
    for r, (col, lab) in enumerate([("pumped_m3", "Pumped volume (m$^3$ ha$^{-1}$ season$^{-1}$)"),
                                    ("viol_days", "Threshold-violation days")]):
        a = ax[r, c]
        data = [main[(main.season == s) & (main.strategy == st)][col].to_numpy() for st in STRATS]
        bp = a.boxplot(data, widths=0.55, patch_artist=True, showfliers=False, medianprops=dict(color="k"))
        for patch, st in zip(bp["boxes"], STRATS):
            patch.set_facecolor(COLORS[st]); patch.set_alpha(0.55)
        for i, dd in enumerate(data):
            a.scatter(i + 1 + rng.uniform(-0.15, 0.15, len(dd)), dd, s=6, color="k", alpha=0.6, zorder=3)
        if r == 0:
            a.set_title(s)
        if c == 0:
            a.set_ylabel(lab, fontsize=8)
        a.set_xticks(range(1, len(STRATS) + 1), STRATS, rotation=45, fontsize=7.5)
fig.tight_layout()
fig.savefig(F / "fig_strategy_comparison.pdf"); fig.savefig(F / "fig_strategy_comparison.png", dpi=200)

# ---- PV sweep
sw = pd.read_csv(T / "e02_pv_sweep.csv")
kwp0 = sw[sw.mult == 1.0].kwp.iloc[0]
agg = sw.groupby(["season", "strategy", "mult"]).agg(viol=("viol_days", "median"), pumped=("pumped_m3", "median"),
                                                      etdef=("et_deficit_mm", "median"),
                                                      viol_mean=("viol_days", "mean")).reset_index()
agg.round(3).to_csv(T / "e03_pv_sweep_summary.csv", index=False)
h4 = []
for s in SEAS:
    for st in ["CF", "AWD", "AWD-R", "SA-MPC"]:
        g = agg[(agg.season == s) & (agg.strategy == st)].sort_values("mult")
        ok = g[g.viol <= 2]
        okm = g[g.viol_mean <= 2]
        h4.append({"season": s, "strategy": st, "min_mult_median_viol_le2": ok.mult.min() if len(ok) else np.nan,
                   "min_kwp_median": ok.mult.min() * kwp0 if len(ok) else np.nan,
                   "min_mult_mean_viol_le2": okm.mult.min() if len(okm) else np.nan})
pd.DataFrame(h4).round(3).to_csv(T / "e03_h4_min_pv.csv", index=False)
fig, ax = plt.subplots(2, 3, figsize=(10, 5.2), sharex=True)
for c, s in enumerate(SEAS):
    for st in ["CF", "AWD", "AWD-R", "SA-MPC"]:
        g = agg[(agg.season == s) & (agg.strategy == st)]
        ax[0, c].plot(g.mult * kwp0, g.pumped, marker="o", ms=3, color=COLORS[st], label=st)
        ax[1, c].plot(g.mult * kwp0, g.viol_mean, marker="o", ms=3, color=COLORS[st], label=st)
    ax[0, c].set_title(s)
    ax[1, c].set_xlabel("PV array (kWp ha$^{-1}$)")
    ax[1, c].axhline(2, color="0.4", ls=":", lw=0.8)
    for r in (0, 1):
        ax[r, c].axvline(kwp0, color="0.6", ls="--", lw=0.8)
ax[0, 0].set_ylabel("Median pumped (m$^3$ ha$^{-1}$)")
ax[1, 0].set_ylabel("Mean violation days")
ax[0, 2].legend(frameon=False, fontsize=7.5)
fig.tight_layout()
fig.savefig(F / "fig_pv_sweep.pdf"); fig.savefig(F / "fig_pv_sweep.png", dpi=200)

# ---- Sensitivity table
se = pd.read_csv(T / "e02_sensitivity.csv")
sg = se.groupby(["set", "season", "strategy"]).agg(kwp=("design_kwp", "first"), pumped=("pumped_m3", "median"),
                                                    viol=("viol_days", "median"), viol_mean=("viol_days", "mean"),
                                                    energy=("energy_kwh", "median")).reset_index()
piv = sg.pivot_table(index=["set", "season"], columns="strategy", values=["pumped", "viol_mean"]).round(1)
piv[("kwp", "")] = sg.groupby(["set", "season"]).kwp.first().round(2)
piv[("saving_pct", "")] = (100 * (1 - piv[("pumped", "SA-MPC")] / piv[("pumped", "AWD")])).round(1)
piv.to_csv(T / "e03_sensitivity_summary.csv")

# ---- Forecast-source / ablation table
fa = pd.read_csv(T / "e02_forecast_ablation.csv")
fa["variant"] = np.where(fa.ablation.notna() if "ablation" in fa else False, fa.get("ablation"),
                         fa.fsource + ", λ=" + fa.lam.astype(str))
fg = fa.groupby(["variant", "season"]).agg(pumped=("pumped_m3", "median"), viol_mean=("viol_days", "mean"),
                                           etdef=("et_deficit_mm", "mean")).reset_index()
fg.pivot(index="variant", columns="season", values=["pumped", "viol_mean"]).round(1).to_csv(T / "e03_ablation_summary.csv")

# ---- Cap scenario
cp = pd.read_csv(T / "e02_cap_scenario.csv")
cp.groupby("strategy")[["pumped_m3", "viol_days", "et_deficit_mm", "unmet_m3", "cap_m3"]].median().round(1).to_csv(
    T / "e03_cap_summary.csv")

# ---- Example trace: Boro test year whose AWD pumped volume is closest to the AWD median
tr = pd.read_pickle(ROOT / "results" / "e02_traces.pkl")
b = main[(main.season == "Boro") & (main.strategy == "AWD")]
yr = int(b.iloc[(b.pumped_m3 - b.pumped_m3.median()).abs().argsort().iloc[0]].year)
fig, ax = plt.subplots(3, 1, figsize=(8, 6.2), sharex=True, gridspec_kw=dict(height_ratios=[2.2, 1.3, 1]))
for st in ["AWD", "SA-MPC"]:
    t, _ = tr[("Boro", yr, st)]
    ax[0].plot(t.index, t.s, color=COLORS[st], lw=1.4, label=f"{st} storage")
    ax[1].bar(t.index + pd.Timedelta(hours=(-5 if st == "AWD" else 5)), t.pumped_m3, width=0.4, color=COLORS[st],
              label=f"{st} pumped")
t, _ = tr[("Boro", yr, "SA-MPC")]
ax[0].step(t.index, t.s_min.replace(-np.inf, np.nan), where="mid", color="k", ls="--", lw=1, label="Stage minimum")
ax[0].axhline(0, color="0.5", lw=0.6)
ax[0].set_ylabel("Storage S (mm)"); ax[0].legend(frameon=False, fontsize=7.5, ncol=3)
ax[1].plot(t.index, t.vmax_m3, color="#E69F00", lw=1, label="PV-limited capacity")
ax[1].set_ylabel("m$^3$ d$^{-1}$"); ax[1].legend(frameon=False, fontsize=7.5, ncol=3)
ax[2].bar(t.index, t.rain, color="#56B4E9", width=0.8, label="Rain")
ax[2].plot(t.index, t.et0, color="#D55E00", lw=1, label="ET$_0$")
ax[2].set_ylabel("mm d$^{-1}$"); ax[2].legend(frameon=False, fontsize=7.5)
ax[0].set_title(f"Boro {yr} (test year with median AWD pumping)", fontsize=9)
fig.tight_layout()
fig.savefig(F / "fig_trace_boro.pdf"); fig.savefig(F / "fig_trace_boro.png", dpi=200)
open(T / "e03_trace_year.txt", "w").write(str(yr))

# ---- Water-balance components figure (unconstrained AWD)
wb = req[req.strategy == "AWD"].groupby("season")[["rain_mm", "pumped_field_m3", "pumped_prep_m3", "etc_mm", "sp_mm",
                                                    "runoff_mm"]].median().reindex(SEAS)
fig, ax = plt.subplots(figsize=(6.4, 3.2))
x = np.arange(3)
ax.bar(x - 0.2, wb.rain_mm, 0.38, color="#56B4E9", label="Rain (field period)")
ax.bar(x - 0.2, wb.pumped_field_m3 / 10 * Params().farm.eta_conv, 0.38, bottom=wb.rain_mm, color="#0072B2",
       label="Net irrigation (field period)")
ax.bar(x + 0.2, wb.etc_mm, 0.38, color="#D55E00", label="ET$_c$")
ax.bar(x + 0.2, wb.sp_mm, 0.38, bottom=wb.etc_mm, color="#E69F00", label="Seepage + percolation")
ax.bar(x + 0.2, wb.runoff_mm, 0.38, bottom=wb.etc_mm + wb.sp_mm, color="#999999", label="Bund overflow")
ax.set_xticks(x, SEAS); ax.set_ylabel("mm season$^{-1}$ (median 2015–2025)")
ax.legend(frameon=False, fontsize=7.5, loc="upper left")
fig.tight_layout()
fig.savefig(F / "fig_water_balance.pdf"); fig.savefig(F / "fig_water_balance.png", dpi=200)

# ---- E04: explanation-layer audit on every SA-MPC field day in the test traces + adversarial injection
rng = np.random.default_rng(20261124)
n_txt = n_bad = n_inj = n_det = n_coll = 0
phi = Params().soil.drainable_porosity
for (s, y, st), (t, log) in tr.items():
    if st != "SA-MPC":
        continue
    flags = {d for d, code, _ in log if code == "PLANNED_DEFICIT"}
    f = t[t.phase == "field"]
    for date, r in f.iterrows():
        D = Decision(str(date.date()), s, int(r.dat), float(r.pumped_m3), float(r.pumped_m3 / 10),
                     float(r.s0), float(r.s_min) if np.isfinite(r.s_min) else -999.0,
                     float(r.rain), float(r.vmax_m3), bool(r.s_min == 0),
                     ("PLANNED_DEFICIT",) if str(date.date()) in flags else ())
        for lang in ("en", "bn"):
            out = explain(D, lang)
            n_txt += 1
            n_bad += len(check_numbers(out["text"], out["allowed"]))
            # adversarial: replace the first engine number by a different value
            tok = f"{D.pump_m3:.0f}" if D.pump_m3 > 0.5 else f"{D.dat}"
            fake = str(int(tok) + int(rng.integers(7, 400)))
            src = tok.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")) if lang == "bn" else tok
            dst = fake.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")) if lang == "bn" else fake
            pat = re.compile(r"(?<![\d.০-৯])" + re.escape(src) + r"(?![\d.০-৯])")
            if pat.search(out["text"]):
                n_inj += 1
                bad = check_numbers(pat.sub(dst, out["text"], count=1), out["allowed"])
                n_det += int(fake in bad)
                n_coll += int(fake in out["allowed"])  # substituted value equals another legitimate number
audit = {"explanations": n_txt, "unsupported_numbers_in_templates": n_bad, "adversarial_cases": n_inj,
         "adversarial_detected": n_det, "detection_rate": n_det / max(n_inj, 1),
         "collisions_with_allowed": n_coll, "detection_rate_excl_collisions": n_det / max(n_inj - n_coll, 1)}
pd.Series(audit).to_csv(T / "e04_explanation_audit.csv", header=["value"])
print(audit)
print(pd.DataFrame(h4).round(2).to_string())
print(piv.to_string())
print(fg.pivot(index="variant", columns="season", values=["pumped", "viol_mean"]).round(1).to_string())
print(pd.read_csv(T / "e03_cap_summary.csv").to_string())
print(rr.round(0).to_string())
