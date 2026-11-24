"""E00: data characterisation -- monthly climatology, season calendar, POWER vs ERA5 rainfall agreement,
irradiance/PV-yield trend. Outputs: results/tables/e00_*.csv, results/figures/fig_climate*.pdf"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import kendalltau, pearsonr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.config import Params, SEASONS  # noqa: E402
from solarintel.harness import capacity, season_dates, weather  # noqa: E402
from solarintel.plotstyle import COLORS, style  # noqa: E402
from solarintel.weather import era5_daily  # noqa: E402

OUT, FIG = ROOT / "results" / "tables", ROOT / "results" / "figures"
OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
w = weather()
e = era5_daily()
style()

# Monthly climatology 2001-2025
mon = pd.DataFrame({
    "rain_mm": w["rain"].resample("MS").sum().groupby(lambda d: d.month).mean(),
    "rs_MJ_d": w["rs"].groupby(w.index.month).mean(),
    "et0_mm_d": w["et0"].groupby(w.index.month).mean(),
    "tmax_C": w["tmax"].groupby(w.index.month).mean(),
    "tmin_C": w["tmin"].groupby(w.index.month).mean(),
    "rh_pct": w["rh"].groupby(w.index.month).mean(),
    "wet_days": (w["rain"] >= 1).resample("MS").sum().groupby(lambda d: d.month).mean(),
})
mon.round(2).to_csv(OUT / "e00_monthly_climatology.csv")
annual = pd.DataFrame({"power_rain": w["rain"].resample("YS").sum(), "era5_rain": e["rain"].resample("YS").sum(),
                       "power_rs": w["rs"].resample("YS").mean(), "et0": w["et0"].resample("YS").sum()})
annual.index = annual.index.year
annual.round(1).to_csv(OUT / "e00_annual.csv")

# POWER vs ERA5 agreement
j = pd.concat([w["rain"].rename("p"), e["rain"].rename("e")], axis=1).dropna()
jm = j.resample("MS").sum()
occ_p, occ_e = j.p >= 1, j.e >= 1
agree = {
    "daily_r": pearsonr(j.p, j.e)[0], "monthly_r": pearsonr(jm.p, jm.e)[0],
    "annual_mean_power_mm": annual.power_rain.mean(), "annual_mean_era5_mm": annual.era5_rain.mean(),
    "wet_day_freq_power": occ_p.mean(), "wet_day_freq_era5": occ_e.mean(),
    "wet_day_hit_rate": (occ_p & occ_e).sum() / occ_p.sum(),
    "rs_daily_r": pearsonr(*pd.concat([w["rs"], e["rs"]], axis=1).dropna().T.values)[0],
}
tau, p_tau = kendalltau(annual.index, annual.power_rs)
cap1 = capacity(Params(), 1.0)
yld = cap1["e_pv"].groupby(cap1.index.year).sum().loc[2001:2025]
tau_y, p_y = kendalltau(yld.index, yld.values)
slope = np.polyfit(yld.index, yld.values, 1)[0]
agree.update({"rs_trend_kendall_tau": tau, "rs_trend_p": p_tau, "pv_yield_tau": tau_y, "pv_yield_p": p_y,
              "pv_yield_slope_kwh_kwp_per_yr": slope, "pv_yield_mean_2001_2014": yld.loc[:2014].mean(),
              "pv_yield_mean_2015_2025": yld.loc[2015:].mean()})
pd.Series(agree).round(4).to_csv(OUT / "e00_power_era5_agreement.csv", header=["value"])
print(pd.Series(agree).round(3).to_string())
print(mon.round(1).to_string())

# Seasonal weather summary per season (field period), 2001-2025
rows = []
for s in SEASONS:
    for y in range(2001, 2026):
        _, tp, end = season_dates(s, y)
        d = w.loc[tp:end - pd.Timedelta(days=1)]
        rows.append({"season": s, "year": y, "rain_mm": d.rain.sum(), "et0_mm": d.et0.sum(), "rs_MJ_d": d.rs.mean(),
                     "dry_spell_max_d": (d.rain < 1).astype(int).groupby((d.rain >= 1).cumsum()).sum().max()})
sw = pd.DataFrame(rows)
sw.round(2).to_csv(OUT / "e00_season_weather.csv", index=False)
print(sw.groupby("season")[["rain_mm", "et0_mm", "rs_MJ_d", "dry_spell_max_d"]].describe().round(1).T.to_string())

# Figure: climatology + season calendar
fig, ax = plt.subplots(figsize=(7.2, 3.6))
m = np.arange(1, 13)
ax.bar(m, mon.rain_mm, color="#56B4E9", width=0.7, label="Rainfall (mm month$^{-1}$)")
ax.set_ylabel("Rainfall (mm month$^{-1}$)")
ax.set_xticks(m, ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
ax2 = ax.twinx()
ax2.plot(m, mon.et0_mm_d * 30.4, color="#D55E00", marker="o", ms=3, label="ET$_0$ (mm month$^{-1}$)")
ax2.plot(m, mon.rs_MJ_d * 10, color="#E69F00", ls="--", label="Irradiance ×10 (MJ m$^{-2}$ d$^{-1}$)")
ax2.set_ylabel("ET$_0$ (mm month$^{-1}$) / irradiance×10")
ax2.spines["right"].set_visible(True)
ax2.grid(False)
ymax = max(mon.rain_mm.max(), 1) * 1.25
for i, s in enumerate(["Boro", "Aus", "Aman"]):
    _, tp, end = season_dates(s, 2021)
    x0 = tp.month + (tp.day - 1) / 30.4 - 0.5
    x1 = end.month + (end.day - 1) / 30.4 - 0.5
    ax.plot([x0, x1], [ymax * (0.98 - 0.06 * i)] * 2, lw=5, color=COLORS[s], solid_capstyle="butt")
    ax.text(x1 + 0.1, ymax * (0.98 - 0.06 * i), s, va="center", fontsize=8)
ax.set_ylim(0, ymax * 1.03)
h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
ax.legend(h1 + h2, l1 + l2, loc="center left", frameon=False, fontsize=7.5, bbox_to_anchor=(0.0, 0.62))
fig.tight_layout()
fig.savefig(FIG / "fig_climate.pdf"); fig.savefig(FIG / "fig_climate.png", dpi=200)

# Figure: annual rainfall POWER vs ERA5 and PV yield trend
fig, ax = plt.subplots(1, 2, figsize=(9, 3.0))
ax[0].plot(annual.index, annual.power_rain, marker="o", ms=3, color="#0072B2", label="NASA POWER")
ax[0].plot(annual.index, annual.era5_rain, marker="s", ms=3, color="#D55E00", label="ERA5 (Open-Meteo)")
ax[0].set_ylabel("Annual rainfall (mm)"); ax[0].legend(frameon=False)
ax[1].plot(yld.index, yld.values, marker="o", ms=3, color="#E69F00")
ax[1].plot(yld.index, np.polyval(np.polyfit(yld.index, yld.values, 1), yld.index), color="0.3", ls="--", lw=1)
ax[1].set_ylabel("Modelled PV DC yield (kWh kWp$^{-1}$ yr$^{-1}$)")
for a in ax:
    a.set_xlabel("Year")
fig.tight_layout()
fig.savefig(FIG / "fig_data_crosscheck.pdf"); fig.savefig(FIG / "fig_data_crosscheck.png", dpi=200)
