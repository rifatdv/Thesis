"""Stage 6: seasonal water requirements (unconstrained supply), design volumes and solar pumping system sizing.
Requirements: all years 2015-2025 (descriptive). Design and sizing: training years 2015-2021 only.
Outputs: results/tables/e03_*.csv, models/system_design.json, figures (water balance, sizing, pump performance)."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel import config as C  # noqa: E402
from solarintel.acquire import SITES  # noqa: E402
from solarintel.data import soil_params  # noqa: E402
from solarintel.harness import (TRAIN_YEARS, System, build_inputs, pv_module, season_window, site_daily,  # noqa: E402
                                system_capacity)
from solarintel.plotstyle import COL, style  # noqa: E402
from solarintel.sim import Strategy, kc_curve, rule_decision, simulate  # noqa: E402
from solarintel.sizing import daily_capacity, pump_for_array, size_system  # noqa: E402

T, F = ROOT / "results" / "tables", ROOT / "results" / "figures"
style()
SEASONS = ["Aus", "Aman", "Boro"]
YEARS = range(2015, 2026)
BIG = System(n_modules=1500, head_static_m=C.GW_DEPTH_M + C.DRAWDOWN_M)   # effectively unconstrained supply
dec = lambda st, i, j, h, w, kc, lv, inp, soil, b: rule_decision(st, i, j, h, w, kc, lv, inp, soil)  # noqa: E731

# ---------------- 1. unconstrained requirements (AWD rule and fixed schedule)
rows = []
for s in SITES:
    for sn in SEASONS:
        for y in YEARS:
            season, inp, soil = build_inputs(s, sn, y, BIG, None, None, oracle=True, use_prep_window=False)
            for strat in ("AWD", "FIXED"):
                m, tr = simulate(season, inp, Strategy(strat), soil, dec)
                rows.append({"site": s, "season": sn, "year": y, "strategy": strat, **m,
                             "field_days": season.field_days})
req = pd.DataFrame(rows)
req["gross_field_mm"] = req.pumped_field_m3 / 10
req["gross_prep_mm"] = req.pumped_prep_m3 / 10
req["gross_total_mm"] = req.pumped_m3 / 10
req.round(3).to_csv(T / "e03_requirements_all.csv", index=False)
summ = req[req.strategy == "AWD"].groupby(["season", "site"])[[
    "rain_mm", "eff_rain_mm", "etc_mm", "perc_mm", "runoff_mm", "gross_prep_mm", "gross_field_mm", "gross_total_mm"]].median()
summ.round(0).to_csv(T / "e03_requirements_median.csv")

# ---------------- 2. design volumes and sizing (training years only)
design = {}
siz = []
for s in SITES:
    d = site_daily(s)
    soil = soil_params(s)
    poa = pv_module(s)["poa"].tz_convert("Asia/Dhaka")
    poa_d = poa.groupby(poa.index.tz_localize(None).normalize()).sum() / 1000.0
    pmod = pv_module(s)["p_module_w"]
    for sn in SEASONS:
        crop, prep, days, dem = [], [], [], []
        for y in TRAIN_YEARS:
            season, start, tp, end = season_window(sn, y)
            dd = pd.date_range(tp, end - pd.Timedelta(days=1))
            kc = kc_curve(season)
            crop.append(kc * d["et0"].reindex(dd).to_numpy() + soil.sp_mm_d)
            dem.append(pd.Series(crop[-1] / 1000 * C.AREA_M2 / C.ETA_APP, index=dd))
            r = req[(req.site == s) & (req.season == sn) & (req.year == y) & (req.strategy == "AWD")].iloc[0]
            prep.append(r.pumped_prep_m3 / season.prep_days)
            days.append(dd)
        crop = np.nanmean(np.array(crop), axis=0)
        v_crop = float(pd.Series(crop).rolling(15).mean().max()) / 1000 * C.AREA_M2 / C.ETA_APP
        v_prep = float(np.mean(prep))
        v_d = v_crop   # conventional crop-based design; land preparation reported separately (see prep_days_needed)
        ddays = pd.DatetimeIndex(np.concatenate(days))
        for gw in (6.0, 12.0, 18.0, 25.0):
            hs = gw + C.DRAWDOWN_M
            r = size_system(v_d, v_crop, v_prep, pmod, poa_d, ddays, hs, C.FRICTION_M, C.ETA_PUMP_MAX, C.MODULE_W,
                            demand_m3d=pd.concat(dem))
            row = {"site": s, "season": sn, "gw_depth_m": gw, "tdh_m": hs + C.FRICTION_M, **r.__dict__}
            # days the sized system needs to deliver the (mean training-year) land-preparation volume
            pmp = pump_for_array(r.n_modules, C.MODULE_W, hs, C.FRICTION_M, C.ETA_PUMP_MAX)
            capd = daily_capacity(pmod, r.n_modules, pmp)[0]
            prep_vol = v_prep * season.prep_days
            dd = []
            for y in TRAIN_YEARS:
                _, st0, _, _ = season_window(sn, y)
                c = capd.loc[st0: st0 + pd.Timedelta(days=60)].cumsum()
                dd.append(int((c < prep_vol).sum()) + 1)
            row["prep_volume_m3"] = prep_vol
            row["prep_days_needed_median"] = float(np.median(dd))
            siz.append(row)
            if gw == C.GW_DEPTH_M:
                design[(s, sn)] = row
siz = pd.DataFrame(siz)
siz.round(3).to_csv(T / "e03_sizing.csv", index=False)
system = {}
for s in SITES:
    best = max((design[(s, sn)] for sn in SEASONS), key=lambda r: r["n_modules"])
    # land-preparation window per season = days the governing system needs (training-year median), min 7 d
    sysm = System(int(best["n_modules"]), C.GW_DEPTH_M + C.DRAWDOWN_M)
    pmp = pump_for_array(sysm.n_modules, C.MODULE_W, sysm.head_static_m, C.FRICTION_M, C.ETA_PUMP_MAX)
    capd = daily_capacity(pv_module(s)["p_module_w"], sysm.n_modules, pmp)[0]
    prep_days = {}
    for sn in SEASONS:
        vol = design[(s, sn)]["prep_volume_m3"]
        dd = []
        for y in TRAIN_YEARS:
            _, st0, _, _ = season_window(sn, y)
            c = capd.loc[st0: st0 + pd.Timedelta(days=60)].cumsum()
            dd.append(int((c < vol).sum()) + 1)
        prep_days[sn] = int(max(C.PREP_DAYS, np.median(dd)))
    system[s] = {"n_modules": int(best["n_modules"]), "kwp": best["kwp"], "governing_season": best["season"],
                 "pump_kw": best["pump_kw"], "q_bep_m3h": best["q_bep_m3h"], "head_static_m": C.GW_DEPTH_M + C.DRAWDOWN_M,
                 "prep_days": prep_days}
json.dump(system, open(ROOT / "models" / "system_design.json", "w"), indent=1)

# ---------------- 3. figures
# water balance per season (median across sites and years, AWD unconstrained)
wb = req[req.strategy == "AWD"].groupby("season")[["rain_mm", "eff_rain_mm", "etc_mm", "perc_mm", "runoff_mm",
                                                    "gross_prep_mm", "gross_field_mm"]].median().reindex(SEASONS)
fig, ax = plt.subplots(figsize=(7.5, 3.4)); x = np.arange(3)
ax.bar(x - 0.2, wb.eff_rain_mm, 0.38, color=COL["rain"], label="Effective rainfall")
ax.bar(x - 0.2, wb.gross_field_mm * C.ETA_APP, 0.38, bottom=wb.eff_rain_mm, color=COL["obs"], label="Net irrigation (field period)")
ax.bar(x + 0.2, wb.etc_mm, 0.38, color=COL["et0"], label="Crop evapotranspiration")
ax.bar(x + 0.2, wb.perc_mm, 0.38, bottom=wb.etc_mm, color=COL["solar"], label="Seepage and percolation")
ax.set_xticks(x, SEASONS); ax.set_ylabel("mm per season (median, 4 sites × 2015–2025)")
ax.legend(fontsize=7.5, ncol=2, loc="upper left")
fig.tight_layout(); fig.savefig(F / "fig_water_balance.png", dpi=300); fig.savefig(F / "fig_water_balance.svg"); plt.close(fig)

# seasonal irrigation requirement distribution
fig, ax = plt.subplots(figsize=(7.5, 3.2))
data = [req[(req.strategy == "AWD") & (req.season == sn)].gross_total_mm for sn in SEASONS]
bp = ax.boxplot(data, patch_artist=True, widths=0.5, showfliers=True)
for p, sn in zip(bp["boxes"], SEASONS):
    p.set_facecolor(COL[sn]); p.set_alpha(0.6)
ax.set_xticks([1, 2, 3], SEASONS); ax.set_ylabel("Gross irrigation requirement (mm season⁻¹)")
ax.set_title("Unconstrained AWD requirement incl. land preparation (4 sites × 11 years)", fontsize=9)
fig.tight_layout(); fig.savefig(F / "fig_requirements.png", dpi=300); fig.savefig(F / "fig_requirements.svg"); plt.close(fig)

# sizing
fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
b = siz[siz.gw_depth_m == C.GW_DEPTH_M]
w = 0.2
for i, s in enumerate(SITES):
    g = b[b.site == s].set_index("season").reindex(SEASONS)
    ax[0].bar(np.arange(3) + (i - 1.5) * w, g.kwp, w, label=s)
ax[0].set_xticks(range(3), SEASONS); ax[0].set_ylabel("PV array (kWp ha⁻¹), simulation-based")
ax[0].legend(fontsize=7); ax[0].set_title(f"(a) Required PV by season (groundwater {C.GW_DEPTH_M:.0f} m)", fontsize=9)
for sn in SEASONS:
    g = siz[(siz.season == sn) & (siz.site == "Naogaon Sadar")]
    ax[1].plot(g.tdh_m, g.kwp, "o-", color=COL[sn], label=f"{sn}: simulation")
    ax[1].plot(g.tdh_m, g.analytic_kwp, "x--", color=COL[sn], label=f"{sn}: analytical")
ax[1].set_xlabel("Total dynamic head (m)"); ax[1].set_ylabel("PV array (kWp ha⁻¹)")
ax[1].legend(fontsize=6.5, ncol=2); ax[1].set_title("(b) Head sensitivity, Naogaon Sadar", fontsize=9)
fig.tight_layout(); fig.savefig(F / "fig_sizing.png", dpi=300); fig.savefig(F / "fig_sizing.svg"); plt.close(fig)

# pump performance (Naogaon Sadar design system)
sd = system["Naogaon Sadar"]
pump = pump_for_array(sd["n_modules"], C.MODULE_W, sd["head_static_m"], C.FRICTION_M, C.ETA_PUMP_MAX)
fig, ax = plt.subplots(1, 3, figsize=(11, 3.3))
qq = np.linspace(0, pump.q_bep_m3h * 1.4, 100)
for n in (0.7, 0.8, 0.9, 1.0):
    ax[0].plot(qq, np.where(pump.h0 * n ** 2 - pump.a * qq ** 2 > 0, pump.h0 * n ** 2 - pump.a * qq ** 2, np.nan), lw=1.2, label=f"pump n={n:.1f}")
ax[0].plot(qq, pump.h_static_m + pump.k * qq ** 2, "k--", lw=1.2, label="system curve")
ax[0].set_ylim(0, pump.h0 * 1.05); ax[0].set_xlabel("Flow Q (m³ h⁻¹)"); ax[0].set_ylabel("Head (m)"); ax[0].legend(fontsize=6.5)
ax[0].set_title("(a) Pump and system curves", fontsize=9)
pt, qt, ht, nt = pump.curve()
ax[1].plot(pt / 1000, qt, color=COL["obs"]); ax[1].set_xlabel("Electrical input power (kW)"); ax[1].set_ylabel("Flow (m³ h⁻¹)")
ax[1].axvline(pump.start_power_w() / 1000, color="0.5", ls=":", lw=1, label="start-up threshold (D-6B-007)")
ax[1].legend(fontsize=6.5); ax[1].set_title("(b) Flow versus power (VFD)", fontsize=9)
pump_, cap, e, pv, qh, ph = system_capacity("Naogaon Sadar", System(sd["n_modules"], sd["head_static_m"]))
cm = cap.groupby(cap.index.month)
ax[2].boxplot([cm.get_group(m).values for m in range(1, 13)], showfliers=False, patch_artist=True,
              boxprops=dict(facecolor=COL["solar"], alpha=0.5))
ax[2].set_xticks(range(1, 13), list("JFMAMJJASOND")); ax[2].set_ylabel("Daily pumping capacity (m³ d⁻¹)")
ax[2].set_title("(c) Solar-limited daily capacity 2015–2025", fontsize=9)
fig.tight_layout(); fig.savefig(F / "fig_pump.png", dpi=300); fig.savefig(F / "fig_pump.svg"); plt.close(fig)

print(summ.round(0).to_string()); print(siz[siz.gw_depth_m == C.GW_DEPTH_M].round(2).to_string()); print(json.dumps(system, indent=1))
