"""Stage 4: preprocessing, quality control and exploratory data analysis.
Outputs: datasets/processed/*.csv, results/tables/e01_*.csv, results/figures/fig_*.png, appends to DATASET_REGISTRY.md"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from shapely.geometry import shape  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.acquire import SITES, slug, upazila_centroids  # noqa: E402
from solarintel.config import BAMIS_WEEKS, week_start  # noqa: E402
from solarintel.data import (PROC, RAW, build_site, chirps_monthly, chirps_monthly_stack, elevations, era5_daily,  # noqa: E402
                             era5land_daily, power_daily, soil_table)
from solarintel.plotstyle import COL, style  # noqa: E402

T, F = ROOT / "results" / "tables", ROOT / "results" / "figures"


def save_png_svg(fig, stem):
    """Raster (300 dpi) for the thesis DOCX and vector (SVG) for print/inspection."""
    fig.tight_layout(); fig.savefig(f"{stem}.png", dpi=300); fig.savefig(f"{stem}.svg")
T.mkdir(parents=True, exist_ok=True); F.mkdir(parents=True, exist_ok=True); PROC.mkdir(parents=True, exist_ok=True)
style()

# ---------------- processed tables + grid cells
grid = []
sites = {}
for s in SITES:
    df = build_site(s)
    df.to_csv(PROC / f"daily_{slug(s)}.csv", index_label="date")
    sites[s] = df
    lat, lon = upazila_centroids()[s]
    months, arr, tr = chirps_monthly_stack()
    grid.append({"site": s, "lat": lat, "lon": lon, "elev_m": elevations()[s],
                 "power_point": str(power_daily(s).attrs["power_lonlat"][:2]),
                 "era5_grid": str(era5_daily(s).attrs["grid"]), "era5land_grid": str(era5land_daily(s).attrs["grid"]),
                 "chirps_col": int((lon - tr[2]) / tr[0]), "chirps_row": int((lat - tr[5]) / tr[4])})
pd.DataFrame(grid).to_csv(PROC / "site_grid_cells.csv", index=False)

# ---------------- coverage / missing values
cov = []
cols = {"NASA POWER": ["rain_power", "rs_power", "tmax_power", "rh_power"], "ERA5": ["rain_era5", "u10", "rs_era5"],
        "ERA5-Land": ["tmax", "tmin", "tdew", "rh", "sm_0_to_7cm"], "CHIRPS v3 (monthly)": ["chirps_month_mm"],
        "Derived": ["rain_ref", "et0"]}
for s, df in sites.items():
    for src, cc in cols.items():
        sub = df[cc]
        cov.append({"site": s, "source": src, "start": str(sub.dropna(how="all").index.min().date()),
                    "end": str(sub.dropna(how="all").index.max().date()), "days": len(sub),
                    "missing_pct": round(100 * sub.isna().any(axis=1).mean(), 2)})
cov = pd.DataFrame(cov)
cov.to_csv(T / "e01_coverage.csv", index=False)
flags = pd.concat([df["rain_ref_flag"].value_counts().rename(s) for s, df in sites.items()], axis=1).fillna(0).astype(int)
flags.to_csv(T / "e01_rain_ref_flags.csv")

# ---------------- rainfall product comparison (monthly, annual)
rows, ann = [], []
for s, df in sites.items():
    m = df[["rain_power", "rain_era5", "rain_ref"]].resample("MS").sum(min_count=20)
    m["chirps"] = df["chirps_month_mm"].resample("MS").first()
    for a, b in [("rain_power", "chirps"), ("rain_era5", "chirps"), ("rain_power", "rain_era5")]:
        x = m[[a, b]].dropna()
        rows.append({"site": s, "pair": f"{a} vs {b}", "monthly_r": x.corr().iloc[0, 1],
                     "bias_pct": 100 * (x[a].sum() / x[b].sum() - 1), "n_months": len(x)})
    d = df[["rain_power", "rain_era5", "rain_ref"]].dropna()
    rows.append({"site": s, "pair": "daily rain_power vs rain_ref", "monthly_r": d.corr().loc["rain_power", "rain_ref"],
                 "bias_pct": np.nan, "n_months": len(d)})
    a = m.resample("YS").sum()
    a.index = a.index.year
    a["site"] = s
    ann.append(a)
comp = pd.DataFrame(rows)
comp.round(3).to_csv(T / "e01_rain_comparison.csv", index=False)
ann = pd.concat(ann)
ann.round(1).to_csv(T / "e01_annual_rain.csv")

# ---------------- monthly climatology per site
clim = []
for s, df in sites.items():
    g = df.groupby(df.index.month)
    clim.append(pd.DataFrame({"site": s, "rain_chirps_mm": df["chirps_month_mm"].resample("MS").first().groupby(lambda d: d.month).mean(),
                              "et0_mm_d": g["et0"].mean(), "rs_MJ_d": g["rs_power"].mean(),
                              "tmax_C": g["tmax"].mean(), "tmin_C": g["tmin"].mean(), "rh_pct": g["rh"].mean(),
                              "sm_0_7": g["sm_0_to_7cm"].mean()}))
clim = pd.concat(clim)
clim.round(2).to_csv(T / "e01_monthly_climatology.csv")

# ---------------- soil
soil_table().round(3).to_csv(T / "e01_soil.csv")

# ---------------- district rainfall (CHIRPS, all 11 upazilas) for spatial context
months, arr, tr = chirps_monthly_stack()
up = []
for name, (lat, lon) in upazila_centroids().items():
    sm = chirps_monthly(lat, lon)
    up.append({"upazila": name, "lat": lat, "lon": lon, "elev_m": elevations()[name],
               "annual_mean_mm": sm.groupby(sm.index.year).sum().mean(),
               "boro_JanApr_mm": sm[sm.index.month.isin([1, 2, 3, 4])].groupby(sm.index[sm.index.month.isin([1, 2, 3, 4])].year).sum().mean()})
up = pd.DataFrame(up)
up.round(1).to_csv(T / "e01_upazila_rain.csv", index=False)

# ---------------- FIGURE: study area map
# label offsets (points) chosen so that no label overlaps a marker, another label or the colour bar
LABEL_OFFSET = {"Niamatpur": (-10, -13), "Naogaon Sadar": (-30, 7), "Porsha": (5, 4), "Atrai": (6, -3),
                "Badalgachhi": (5, -9), "Raninagar": (5, -9), "Dhamoirhat": (-20, 5), "Patnitala": (4, 4),
                "Mahadebpur": (4, -9), "Manda": (4, 4), "Sapahar": (4, 4)}
g2 = json.loads((RAW / "boundaries" / "geoBoundaries-BGD-ADM2_simplified.geojson").read_text())
g3 = json.loads((RAW / "boundaries" / "geoBoundaries-BGD-ADM3_simplified.geojson").read_text())
nao = shape(next(f for f in g2["features"] if f["properties"]["shapeName"] == "Naogaon")["geometry"])
fig, ax = plt.subplots(1, 2, figsize=(10, 4.6), gridspec_kw=dict(width_ratios=[1, 1.5]))
for f in g2["features"]:
    geom = shape(f["geometry"])
    for poly in getattr(geom, "geoms", [geom]):
        x, y = poly.exterior.xy
        ax[0].fill(x, y, color="#D55E00" if f["properties"]["shapeName"] == "Naogaon" else "#E8E8E8", ec="white", lw=0.3)
ax[0].set_xlim(88, 92.8); ax[0].set_ylim(20.5, 26.7); ax[0].set_aspect("equal")
ax[0].set_title("(a) Naogaon District in Bangladesh", fontsize=9); ax[0].set_xlabel("Longitude (°E)"); ax[0].set_ylabel("Latitude (°N)")
annual = arr.reshape(len(months) // 12, 12, *arr.shape[1:]).sum(axis=1).mean(axis=0)
ext = [tr[2], tr[2] + tr[0] * arr.shape[2], tr[5] + tr[4] * arr.shape[1], tr[5]]
im = ax[1].imshow(np.where(annual > 0, annual, np.nan), extent=ext, cmap="Blues", alpha=0.85)
cb = fig.colorbar(im, ax=ax[1], shrink=0.75); cb.set_label("CHIRPS v3 mean annual rainfall 2015–2025 (mm)")
for f in g3["features"]:
    geom = shape(f["geometry"])
    if nao.buffer(-0.01).intersects(geom.representative_point()):
        for poly in getattr(geom, "geoms", [geom]):
            x, y = poly.exterior.xy
            ax[1].plot(x, y, color="0.35", lw=0.5)
for poly in getattr(nao, "geoms", [nao]):
    x, y = poly.exterior.xy
    ax[1].plot(x, y, color="k", lw=1.2)
for lonl in np.arange(88.125 - 0.3125, 89.5, 0.625):
    ax[1].axvline(lonl, color="#E69F00", lw=0.7, ls="--")
for latl in np.arange(24.25, 25.5, 0.5):
    ax[1].axhline(latl, color="#E69F00", lw=0.7, ls="--")
for _, r in up.iterrows():
    is_site = r.upazila in SITES
    ax[1].plot(r.lon, r.lat, "o" if is_site else ".", color="#CC0000" if is_site else "0.2", ms=6 if is_site else 3)
    ax[1].annotate(r.upazila, (r.lon, r.lat), fontsize=6.5 if not is_site else 7.5, xytext=LABEL_OFFSET.get(r.upazila, (4, 4)),
                   textcoords="offset points", fontweight="bold" if is_site else "normal",
                   bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.75))
ax[1].set_xlim(88.33, 89.2); ax[1].set_ylim(24.48, 25.27); ax[1].set_aspect("equal")
ax[1].set_title("(b) Upazilas, simulation sites (red), MERRA-2 grid (dashed)", fontsize=9)
ax[1].set_xlabel("Longitude (°E)")
fig.tight_layout(); save_png_svg(fig, F / "fig_study_area"); plt.close(fig)

# ---------------- FIGURE: season calendar (BAMIS)
fig, ax = plt.subplots(figsize=(9, 2.6))
stages = [("Seedbed/prep", "#C8E6C9"), ("Transplanting", "#81C784"), ("Vegetative", "#43A047"),
          ("Heading–flowering", "#F9A825"), ("Grain filling", "#FFCC80"), ("Maturity–harvest", "#A1887F")]
for i, (name, w) in enumerate(BAMIS_WEEKS.items()):
    y = 2 - i
    yr = 2021
    segs = [(w["tp"][0] - 4, w["tp"][0], 0), (w["tp"][0], w["tp"][1] + 1, 1), (w["tp"][1] + 1, w["heading"], 2),
            (w["heading"], w["flowering"] + 1, 3), (w["flowering"] + 1, w["harvest"][0], 4), (w["harvest"][0], w["harvest"][1] + 1, 5)]
    for a, b, k in segs:
        da = week_start(yr, a) if a > 0 else week_start(yr - 1, 52 + a)
        db = week_start(yr, b) if b > 0 else week_start(yr - 1, 52 + b)
        x0 = (pd.Timestamp(da) - pd.Timestamp(f"{yr}-01-01")).days
        ax.barh(y, (pd.Timestamp(db) - pd.Timestamp(da)).days, left=x0, color=stages[k][1], edgecolor="white", height=0.6)
    ax.text(-45, y, f"{name}\n({w['duration']})", va="center", ha="right", fontsize=8)
ax.set_xticks([(pd.Timestamp(f"2021-{m:02d}-01") - pd.Timestamp("2021-01-01")).days for m in range(1, 13)],
              ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
ax.set_xlim(-40, 300); ax.set_yticks([])
ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for _, c in stages], labels=[n for n, _ in stages],
          ncol=6, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.18), frameon=False)
fig.tight_layout(); save_png_svg(fig, F / "fig_calendar"); plt.close(fig)

# ---------------- FIGURE: climatology (Naogaon Sadar) + irradiance patterns
c = clim[clim.site == "Naogaon Sadar"]
fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
mo = np.arange(1, 13)
ax[0].bar(mo, c.rain_chirps_mm, color=COL["rain"], label="Rainfall, CHIRPS v3 (mm month⁻¹)")
a2 = ax[0].twinx()
a2.plot(mo, c.et0_mm_d, "o-", color=COL["et0"], ms=3, label="ET₀ (mm d⁻¹)")
a2.plot(mo, c.rs_MJ_d / 4, "s--", color=COL["solar"], ms=3, label="Irradiance ÷ 4 (MJ m⁻² d⁻¹)")
a2.set_ylabel("ET₀ (mm d⁻¹) / irradiance ÷ 4"); a2.grid(False); a2.spines["right"].set_visible(True)
ax[0].set_ylabel("Rainfall (mm month⁻¹)"); ax[0].set_xticks(mo, list("JFMAMJJASOND"))
h1, l1 = ax[0].get_legend_handles_labels(); h2, l2 = a2.get_legend_handles_labels()
ax[0].legend(h1 + h2, l1 + l2, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False)
ax[0].set_title("(a) Monthly climatology, Naogaon Sadar 2015–2025", fontsize=9)
rs = sites["Naogaon Sadar"]["rs_power"]
piv = rs.groupby([rs.index.year, rs.index.month]).mean().unstack()
ax[1].fill_between(mo, piv.min(), piv.max(), color=COL["solar"], alpha=0.25, label="Range of yearly monthly means")
ax[1].plot(mo, piv.mean(), "o-", color=COL["solar"], ms=3, label="Mean 2015–2025")
ax[1].plot(mo, rs.loc["2024":].groupby(rs.loc["2024":].index.month).mean(), "x:", color="k", ms=4, label="Mean 2024–2025 (test)")
ax[1].set_xticks(mo, list("JFMAMJJASOND")); ax[1].set_ylabel("Daily irradiance (MJ m⁻² d⁻¹)")
ax[1].legend(fontsize=7, frameon=False); ax[1].set_title("(b) Solar irradiance pattern (NASA POWER)", fontsize=9)
fig.tight_layout(); save_png_svg(fig, F / "fig_climatology"); plt.close(fig)

# ---------------- FIGURE: rainfall products
fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
a = ann[ann.site == "Naogaon Sadar"]
ax[0].plot(a.index, a.chirps, "o-", color=COL["obs"], label="CHIRPS v3")
ax[0].plot(a.index, a.rain_era5, "s-", color=COL["era5"], label="ERA5")
ax[0].plot(a.index, a.rain_power, "^-", color=COL["power"], label="NASA POWER")
ax[0].set_ylabel("Annual rainfall (mm)"); ax[0].legend(fontsize=7, frameon=False)
ax[0].set_title("(a) Annual rainfall by product, Naogaon Sadar", fontsize=9)
ax[1].bar(up.upazila, up.annual_mean_mm, color=[COL["site"] if u in SITES else "0.7" for u in up.upazila])
ax[1].set_ylim(up.annual_mean_mm.min() * 0.9, up.annual_mean_mm.max() * 1.03)
ax[1].tick_params(axis="x", rotation=60, labelsize=7); ax[1].set_ylabel("Mean annual rainfall (mm)")
ax[1].set_title("(b) CHIRPS v3 rainfall across Naogaon upazilas", fontsize=9)
fig.tight_layout(); save_png_svg(fig, F / "fig_rain_products"); plt.close(fig)

# ---------------- FIGURE: data coverage
fig, ax = plt.subplots(figsize=(9, 2.8))
srcs = [("NASA POWER daily", "rs_power"), ("NASA POWER hourly", None), ("ERA5 rainfall", "rain_era5"),
        ("ERA5-Land meteorology", "tmax"), ("ERA5-Land soil moisture", "sm_0_to_7cm"), ("CHIRPS v3 monthly", "chirps_month_mm")]
df = sites["Porsha"]
for i, (lab, col) in enumerate(srcs):
    ok = np.ones(len(df), bool) if col is None else df[col].notna().to_numpy()
    ax.scatter(df.index[ok], np.full(ok.sum(), i), marker="|", s=40, color=COL["obs"], lw=0.3)
    ax.scatter(df.index[~ok], np.full((~ok).sum(), i), marker="|", s=40, color="#CC0000", lw=0.6)
nwp = pd.date_range("2024-02-04", "2025-12-31")
ax.scatter(nwp, np.full(len(nwp), len(srcs)), marker="|", s=40, color=COL["nwp"], lw=0.3)
ax.set_yticks(range(len(srcs) + 1), [s for s, _ in srcs] + ["Archived NWP (ECMWF)"], fontsize=8)
for x, lab in [("2022-01-01", "validation"), ("2024-01-01", "test")]:
    ax.axvline(pd.Timestamp(x), color="k", lw=0.8, ls="--"); ax.text(pd.Timestamp(x), len(srcs) + 0.6, lab, fontsize=7)
ax.set_title("Temporal coverage at Porsha (blue: available, red: missing)", fontsize=9)
fig.tight_layout(); save_png_svg(fig, F / "fig_coverage"); plt.close(fig)

# ---------------- registry append
reg = ROOT / "datasets" / "DATASET_REGISTRY.md"
txt = reg.read_text(encoding="utf-8")
marker = "## Measured coverage and quality"
reg.write_text(txt[: txt.index(marker)] + marker + " (auto-generated by experiments/e01_data.py)\n", encoding="utf-8")
with open(reg, "a", encoding="utf-8") as fh:
    fh.write("\n### Coverage per site and source (missing = any listed variable missing)\n\n")
    fh.write(cov.to_markdown(index=False) + "\n\n### Reference-rainfall flags (days)\n\n" + flags.to_markdown() + "\n\n")
    fh.write("### Site grid cells\n\n" + pd.DataFrame(grid).to_markdown(index=False) + "\n")
print(cov.to_string()); print(comp.round(3).to_string()); print(up.round(0).to_string()); print(soil_table().round(3).to_string())
