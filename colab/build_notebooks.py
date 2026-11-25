"""Builds the 12 research notebooks (notebooks/*.ipynb) from the verified experiment code.
Run:  .venv/Scripts/python.exe colab/build_notebooks.py
Each notebook: objective, dependencies, data loading + input validation, methodology (Markdown + equations),
executable code (verified scripts run in the pinned environment via solarintel.nb.run_step, plus in-notebook analysis),
visualisations (PNG 300 dpi + SVG), exports, checkpoint/recovery notes."""
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "notebooks"; OUT.mkdir(exist_ok=True)

SETUP = '''import sys
from pathlib import Path
if "google.colab" in sys.modules:
    from google.colab import drive
    drive.mount("/content/drive")
    sys.path.insert(0, "/content/drive/MyDrive/Solar-Intelligence/src")
else:
    sys.path.insert(0, str((Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()) / "src"))
from solarintel import nb
ctx = nb.setup(need_gpu={gpu})
ROOT = Path(ctx["root"])
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
plt.rcParams.update({{"font.family": "serif", "font.size": 10, "figure.dpi": 110}})
T, FIG = ROOT / "results" / "tables", ROOT / "results" / "figures"
SITES = ["Porsha", "Niamatpur", "Naogaon Sadar", "Atrai"]'''

COMMON_MD = """**Execution environment.** In Colab the first cell mounts Google Drive (`MyDrive/Solar-Intelligence`) and builds the
pinned environment (`colab/setup_env.sh`: Python 3.12, numpy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1, xgboost 3.4.1,
transformers 5.24.0, torch 2.14.1+cu130). Locally it uses `F:\\Solar-Intelligence\\.venv`. Heavy steps run the verified
scripts in `experiments/` through `nb.run_step`, which logs to `logs/<step>.log`.

**Checkpoints and recovery.** Every step is resumable. Completed parts and per-lead checkpoints are reused only if their
provenance (frozen-data SHA-256, code version, configuration) matches; otherwise they are rejected (DECISION_LOG D-6B-004).
After a disconnect, re-run the notebook from the top.

**Data split (fixed by the registered protocol).** Train 2015–2021 · validation 2022–2023 · test 2024–2025. The test
years were also used in a superseded earlier attempt and are therefore not entirely unseen."""


def nbk(title, objective, deps, cells, gpu=False):
    n = nbf.v4.new_notebook()
    n.metadata.update({"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                       "colab": {"provenance": [], "gpuType": "T4"} if gpu else {"provenance": []},
                       "accelerator": "GPU" if gpu else "None"})
    c = [nbf.v4.new_markdown_cell(f"# {title}\n\n**Solar Intelligence — BSc CSE thesis, AIUB (Md Rifat Hosen)**\n\n"
                                  f"## Research objective\n{objective}\n\n## Required dependencies\n{deps}\n\n{COMMON_MD}"),
         nbf.v4.new_code_cell(SETUP.format(gpu=gpu))]
    for kind, src in cells:
        c.append(nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src))
    n.cells = c
    return n


BOOKS = {}

# ------------------------------------------------------------------ 01
BOOKS["01_Dataset_Validation"] = nbk(
    "01 · Dataset Validation",
    "Verify that every input dataset is complete, authentic (checksums), correctly located, in the expected units and "
    "free of physically impossible values before any modelling.",
    "pandas, numpy, matplotlib; inputs `datasets/metadata/*.json`, `datasets/excel/parquet/*.parquet`.",
    [("md", "## 1. Authenticity: SHA-256 checksums\nRaw files are compared with `raw_sha256.json` (hash at download time is also "
            "in `download_log.jsonl`); processed files with the frozen manifest."),
     ("code", '''import hashlib
raw = json.load(open(ROOT / "datasets/metadata/raw_sha256.json"))["files"]
bad = [k for k, v in raw.items() if hashlib.sha256((ROOT / "datasets/raw" / k).read_bytes()).hexdigest() != v]
print(f"raw files: {len(raw)}, checksum mismatches: {len(bad)}", bad[:5])
display(nb.verify_frozen(ctx))
assert not bad'''),
     ("md", "## 2. Excel workbooks ↔ Parquet ↔ source\nEvery Dataset sheet was read back and compared exactly with its source frame and Parquet copy."),
     ("code", '''xv = json.load(open(ROOT / "datasets/excel/excel_verification.json"))
xs = pd.DataFrame(xv["sheets"])[["workbook", "sheet", "rows", "cols", "excel_roundtrip"]]
display(xs); assert (xs.excel_roundtrip == "exact").all()'''),
     ("md", "## 3. Temporal and geographic coverage, missing values\nExpected: 4,018 days per site (2015-01-01…2025-12-31 incl. 3 leap days)."),
     ("code", '''m = pd.read_parquet(ROOT / "datasets/excel/parquet/Master_Dataset_2015_2025__Daily_Master.parquet")
cov = m.groupby("upazila").agg(first=("date", "min"), last=("date", "max"), days=("date", "nunique"),
                               lat=("centroid_lat", "first"), lon=("centroid_lon", "first"), elev_m=("centroid_elev_m", "first"))
display(cov)
assert (cov.days == 4018).all()
miss = m.drop(columns=["date"]).isna().mean().mul(100).round(3)
display(miss[miss > 0].to_frame("missing_%") if (miss > 0).any() else "no missing values in the master dataset")'''),
     ("md", "## 4. Physical plausibility checks\nRules (each must hold on every row): T<sub>min</sub> ≤ T<sub>mean</sub> ≤ T<sub>max</sub>; 0 ≤ RH ≤ 100 %; "
            "rainfall ≥ 0; 0 ≤ R<sub>s</sub> ≤ 1.05·R<sub>so</sub> (clear-sky); 0 ≤ k<sub>t</sub> ≤ 1; volumetric soil water within (0, 0.6); ET0 ≥ 0."),
     ("code", '''rules = {
    "Tmin<=Tmean<=Tmax (ERA5-Land)": (m.tmin <= m.tmean + 1e-9) & (m.tmean <= m.tmax + 1e-9),
    "0<=RH<=100": m.rh.between(0, 100) & m.rh_power.between(0, 100),
    "rain>=0 (ERA5, POWER, ref)": (m.rain_era5 >= 0) & (m.rain_power >= 0) & (m.rain_ref >= 0),
    "0<=Rs<=1.05 Rs_clear (POWER)": (m.rs_power >= 0) & (m.rs_power <= 1.05 * m.rs_clear_power),
    "0<=kt<=1": m.kt.between(0, 1),
    "0<sm<0.6": m[["sm_0_to_7cm", "sm_7_to_28cm", "sm_28_to_100cm"]].apply(lambda s: s.between(0, 0.6)).all(axis=1),
    "ET0>=0": m.et0 >= 0}
chk = pd.DataFrame({"rule": list(rules), "violations": [int((~v).sum()) for v in rules.values()], "rows": len(m)})
display(chk)
chk.to_csv(T / "nb01_plausibility_checks.csv", index=False)'''),
     ("md", "## 5. Spatial dependency (native grid cells)\nSites in the same native cell of a product carry identical values and are not independent."),
     ("code", '''g = pd.read_csv(ROOT / "datasets/processed/site_grid_cells.csv"); display(g)
same = m.pivot(index="date", columns="upazila", values="rs_power").corr().round(4)
print("POWER irradiance correlation between sites (1.0000 = same 1° cell):"); display(same)'''),
     ("code", '''fig, ax = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
for s in SITES:
    d = m[m.upazila == s]
    ax[0].plot(d.date, d.rain_ref.rolling(30).sum(), lw=0.7, label=s)
    ax[1].plot(d.date, d.rs_power.rolling(30).mean(), lw=0.7)
ax[0].set_ylabel("30-d rainfall (mm)"); ax[1].set_ylabel("30-d mean $R_s$ (MJ m$^{-2}$ d$^{-1}$)")
for y in ("2022-01-01", "2024-01-01"):
    for a in ax: a.axvline(pd.Timestamp(y), color="k", ls="--", lw=0.8)
ax[0].legend(ncol=4, fontsize=8); ax[0].set_title("Train | validation | test boundaries (dashed)")
nb.save_fig(fig, ctx, "nb01_coverage_timeseries"); plt.show()'''),
     ])

# ------------------------------------------------------------------ 02
BOOKS["02_Data_Preprocessing"] = nbk(
    "02 · Data Preprocessing",
    "Construct the harmonised daily site tables: reference rainfall, FAO-56 reference evapotranspiration and daily soil "
    "moisture; demonstrate that the frozen processed data are exactly reproducible from the raw files.",
    "Verified code `src/solarintel/data.py`, `et0.py`; reproducibility check `experiments/check_preprocessing.py`.",
    [("md", r"""## Methodology
**Reference rainfall.** ERA5 gives daily timing, CHIRPS v3 (station-blended, 0.05°) gives the monthly total at the site pixel:
$$P_{ref,d} = P_{ERA5,d}\,\frac{P_{CHIRPS,m}}{\sum_{d\in m} P_{ERA5,d}}\quad(\textstyle\sum_{d\in m}P_{ERA5,d}\ge 0.1\ \text{mm}),$$
otherwise the CHIRPS total is spread evenly (flag `even_split`).

**Reference evapotranspiration (FAO-56 Penman–Monteith, Allen et al. 1998, Eq. 6):**
$$ET_0=\frac{0.408\Delta(R_n-G)+\gamma\frac{900}{T+273}u_2(e_s-e_a)}{\Delta+\gamma(1+0.34u_2)}$$
with $T_{max},T_{min},T_{dew}$ from ERA5-Land, $u_2$ from ERA5 10-m wind (FAO-56 Eq. 47), $R_s$ from NASA POWER (CERES).
Choices forced by availability are documented in DECISION_LOG D-2A-002."""),
     ("md", "## 1. Reproduce the frozen processed data from raw (read-only; never overwrites `datasets/processed`)"),
     ("code", '''nb.run_step(ctx, ["experiments/check_preprocessing.py"], "nb02_check_preprocessing")
display(pd.read_csv(T / "preprocessing_reproducibility.csv")[["site", "reproduced"]])'''),
     ("md", "## 2. Reference-rainfall flags and product agreement"),
     ("code", '''display(pd.read_csv(T / "e01_rain_ref_flags.csv"))
display(pd.read_csv(T / "e01_rain_comparison.csv"))'''),
     ("code", '''m = pd.read_parquet(ROOT / "datasets/excel/parquet/Master_Dataset_2015_2025__Daily_Master.parquet")
d = m[m.upazila == "Naogaon Sadar"].set_index("date")
mon = d[["rain_era5", "rain_power", "rain_ref"]].resample("MS").sum().join(d.chirps_month_mm.resample("MS").first())
fig, ax = plt.subplots(1, 2, figsize=(10, 4))
ax[0].scatter(mon.chirps_month_mm, mon.rain_era5, s=8, label="ERA5"); ax[0].scatter(mon.chirps_month_mm, mon.rain_power, s=8, label="POWER")
ax[0].scatter(mon.chirps_month_mm, mon.rain_ref, s=8, label="reference (= CHIRPS by construction)")
lim = mon.max().max(); ax[0].plot([0, lim], [0, lim], "k--", lw=0.8); ax[0].set_xlabel("CHIRPS monthly (mm)"); ax[0].set_ylabel("product monthly (mm)"); ax[0].legend(fontsize=8)
ax[1].scatter(d.et0_openmeteo_era5, d.et0, s=2, alpha=0.3); ax[1].plot([0, 8], [0, 8], "k--", lw=0.8)
ax[1].set_xlabel("Open-Meteo ERA5 ET$_0$ (mm d$^{-1}$)"); ax[1].set_ylabel("study ET$_0$ (mm d$^{-1}$)")
r = np.corrcoef(d.et0_openmeteo_era5, d.et0)[0, 1]; ax[1].set_title(f"Naogaon Sadar ET$_0$ cross-check, r = {r:.3f}")
nb.save_fig(fig, ctx, "nb02_rain_et0_checks"); plt.show()
print("ET0 bias vs Open-Meteo (mm/d):", round((d.et0 - d.et0_openmeteo_era5).mean(), 3))'''),
     ])

# ------------------------------------------------------------------ 03
BOOKS["03_Exploratory_Data_Analysis"] = nbk(
    "03 · Exploratory Data Analysis",
    "Describe rainfall, irradiance, temperature and soil-moisture regimes of Naogaon by season; quantify correlations and "
    "persistence that motivate the forecasting features. Correlations used for feature reasoning are computed on the "
    "training years only (2015–2021) to avoid leakage.",
    "pandas, numpy, matplotlib; input: master dataset (Parquet copy of the frozen CSVs).",
    [("code", '''m = pd.read_parquet(ROOT / "datasets/excel/parquet/Master_Dataset_2015_2025__Daily_Master.parquet")
m["month"], m["year"] = m.date.dt.month, m.date.dt.year
train = m[m.year <= 2021]
clim = m.groupby(["upazila", "month"])[["rain_ref", "rs_power", "et0", "tmax", "tmin"]].mean().round(2)
display(clim.unstack(0).loc[:, "rain_ref"])'''),
     ("code", '''fig, ax = plt.subplots(1, 3, figsize=(12, 3.6))
mc = m.groupby("month")[["rain_ref", "rs_power", "et0"]].mean()
ax[0].bar(mc.index, mc.rain_ref * 30.4); ax[0].set_title("Mean monthly rainfall (mm)")
ax[1].plot(mc.index, mc.rs_power, "o-"); ax[1].set_title("Mean $R_s$ (MJ m$^{-2}$ d$^{-1}$)")
ax[2].plot(mc.index, mc.et0, "o-"); ax[2].set_title("Mean ET$_0$ (mm d$^{-1}$)")
for a, (lo, hi, lab) in zip([ax[0]] * 3, [(1, 4.5, "Boro"), (4.5, 8, "Aus"), (7, 11, "Aman")]):
    a.axvspan(lo, hi, alpha=0.08)
for a in ax: a.set_xticks(range(1, 13))
nb.save_fig(fig, ctx, "nb03_seasonal_cycle"); plt.show()'''),
     ("md", "## Rain occurrence and persistence (training years)\nWet day: $P_{ref} \\ge 1$ mm (forecast definition, `forecast.WET`)."),
     ("code", '''w = train.assign(wet=(train.rain_ref >= 1.0))
occ = w.groupby("month").wet.mean().round(3)
p11 = w.sort_values(["upazila", "date"]).groupby("upazila").wet.apply(lambda s: (s & s.shift(1)).sum() / s.shift(1).sum())
print("P(wet) by month:"); display(occ.to_frame().T)
print("P(wet today | wet yesterday) by site:"); display(p11.round(3).to_frame("p11"))
acf = {k: [train[train.upazila == "Niamatpur"][v].autocorr(k) for v in ("rain_ref", "rs_power")] for k in range(1, 8)}
display(pd.DataFrame(acf, index=["rain_ref", "rs_power"]).round(3))'''),
     ("code", '''cols = ["rain_ref", "rain_era5", "rain_power", "rs_power", "kt", "cloud", "tmax", "tmin", "rh", "tdew", "ps", "qv", "u2", "sm_0_to_7cm", "et0"]
cm = train[train.upazila == "Niamatpur"][cols].corr(method="spearman")
fig, ax = plt.subplots(figsize=(7.5, 6.5)); im = ax.imshow(cm, cmap="RdBu_r", vmin=-1, vmax=1)
ax.set_xticks(range(len(cols)), cols, rotation=90, fontsize=8); ax.set_yticks(range(len(cols)), cols, fontsize=8)
fig.colorbar(im, ax=ax, shrink=0.8, label="Spearman ρ (Niamatpur, 2015–2021)")
nb.save_fig(fig, ctx, "nb03_correlation_train"); plt.show()
cm.round(3).to_csv(T / "nb03_correlation_train.csv")'''),
     ("code", '''ann = m.groupby(["upazila", "year"]).rain_ref.sum().unstack(0)
fig, ax = plt.subplots(figsize=(8, 3.5)); ann.plot(ax=ax, marker="o"); ax.set_ylabel("Annual reference rainfall (mm)")
ax.axvspan(2021.5, 2023.5, alpha=0.1, label="validation"); ax.axvspan(2023.5, 2025.5, alpha=0.2, label="test"); ax.legend(fontsize=8, ncol=3)
nb.save_fig(fig, ctx, "nb03_annual_rain"); plt.show(); ann.round(1).to_csv(T / "nb03_annual_rain.csv")'''),
     ])

# ------------------------------------------------------------------ 04 / 05
FC_MD = r"""## Methodology
**Targets.** Rain occurrence $\mathbb{1}[P_{ref}\ge1\,\text{mm}]$ (probabilistic), rain amount (mm), daily irradiance $R_s$ (MJ m⁻² d⁻¹), leads $k=1\dots7$ d.
**Issue time and latency.** A forecast is issued at the end of day $t$. A predictor with publication latency $L$ is available only up to $t-L$.
*Idealised* (retrospective): all predictors, $L=0$. *Operational*: ERA5/ERA5-Land excluded (2–3-month delay), NASA POWER lagged 3 d (D-2A-003).
**Models.** Logistic/ridge regression, random forest (CPU), XGBoost (**Colab T4 GPU**, D-001), against climatology (±15-day DOY window, training years) and persistence.
**Selection.** Hyper-parameter grid per family on validation 2022–2023 (Brier score / MSE); family chosen by mean validation score. Test 2024–2025 is evaluated once with the frozen configuration, refitted on 2015–2023.
**Metrics.** Brier score $BS=\frac1n\sum(p_i-o_i)^2$, Brier skill $BSS=1-BS/BS_{clim}$, AUC, precision/recall/F1; MAE, RMSE, $R^2$, MSE skill. Lead-1 skill CIs: calendar-month block bootstrap (2,000 resamples).
**Not claimed.** The idealised setting uses reanalysis that is not available in real time (oracle-like upper bound); only the operational setting represents deployable forecasting."""

FC_RUN = '''# Forecasting pipeline (resumable; each part reuses only provenance-valid checkpoints)
import subprocess
nb.run_step(ctx, ["experiments/audit_forecast_checkpoints.py"], "audit_forecast_checkpoints")   # cpu outputs integrity
parts_done = {p: (ROOT / f"results/forecast/run_operational_{p}.pkl").exists() for p in ("cpu", "gpu")}
print("completed parts:", parts_done)
if not parts_done["cpu"]:
    nb.run_step(ctx, ["experiments/e02_forecast.py", "cpu"], "e02_cpu")          # logistic/ridge/RF + baselines (CPU)
if not parts_done["gpu"]:
    if ctx["gpu"]:
        nb.run_step(ctx, ["experiments/e02_forecast.py", "gpu"], "e02_gpu", env={"SI_XGB_DEVICE": "cuda"})
    else:
        print("XGBoost part pending: needs the Colab T4 runtime (D-001).")
if all((ROOT / f"results/forecast/run_operational_{p}.pkl").exists() for p in ("cpu", "gpu")):
    if not (ROOT / "models/forecast_selection.json").exists():
        nb.run_step(ctx, ["experiments/e02_forecast.py", "select"], "e02_select")
    sel = json.load(open(ROOT / "models/forecast_selection.json")); print(json.dumps({k: v["family"] for k, v in sel.items()}))
    gpu_needed = "xgb" in sel["operational"]["family"].values()
    nb.run_step(ctx, ["experiments/e02_forecast.py", "sched_cpu"], "e02_sched_cpu")
    if gpu_needed and ctx["gpu"]:
        nb.run_step(ctx, ["experiments/e02_forecast.py", "sched_gpu"], "e02_sched_gpu", env={"SI_XGB_DEVICE": "cuda"})
    if not (ROOT / "results/tables/e02_forecast_metrics.csv").exists() and (not gpu_needed or ctx["gpu"]):
        nb.run_step(ctx, ["experiments/e02_forecast.py", "final"], "e02_final")
    if not (T / "e02b_feature_importance.csv").exists():
        nb.run_step(ctx, ["experiments/e02b_feature_importance.py"], "e02b_importance",
                    env={"SI_XGB_DEVICE": "cuda" if ctx["gpu"] else "cpu"})'''


def fc_results(targets, label):
    t = repr(targets)
    return [
        ("md", "## Validation grid (2022–2023) — model selection uses these scores only"),
        ("code", f'''for s in ("idealised", "operational"):
    f = T / f"e02_validation_grid_{{s}}.csv"
    if f.exists():
        v = pd.read_csv(f); v = v[v.target.isin({t})]
        print(s); display(v.groupby(["target", "family"]).val_score.agg(["mean", "min"]).round(4))
    else:
        print(f.name, "not yet available")'''),
        ("md", f"## Test results 2024–2025 ({label})"),
        ("code", f'''f = T / "e02_forecast_metrics.csv"
if f.exists():
    mt = pd.read_csv(f); mt = mt[mt.target.isin({t})]
    display(mt[mt.lead.isin([1, 3, 7])].round(3))
    fig, ax = plt.subplots(1, len({t}), figsize=(5 * len({t}), 3.5), squeeze=False)
    for a, tg in zip(ax[0], {t}):
        for (st, mo), g in mt[(mt.target == tg) & (mt.setting != "matched_nwp_days")].groupby(["setting", "model"]):
            a.plot(g.lead, g.skill_clim, marker="o", lw=1, label=f"{{st}}:{{mo}}")
        a.axhline(0, color="k", lw=0.8); a.set_xlabel("lead (d)"); a.set_ylabel("skill vs climatology"); a.set_title(tg)
    ax[0][0].legend(fontsize=7, ncol=2); nb.save_fig(fig, ctx, "nb_{label.split()[0].lower()}_skill_by_lead"); plt.show()
    b = T / "e02_lead1_bootstrap.csv"
    if b.exists():
        bt = pd.read_csv(b); display(bt[bt.target.isin({t})].round(3))
else:
    print("Test metrics not yet available - run the pipeline cell above (needs the GPU part).")'''),
        ("md", "## Feature importance (permutation on validation; models fitted on training years only)\n"
               "**Caveat.** For the linear (ridge/logistic) models many predictors are strongly correlated (e.g. specific humidity, "
               "dew point, cloud amount). Permuting one of a correlated group breaks the compensation between their coefficients and "
               "can inflate its importance, so large values for a single humidity variable are not evidence of a physical driver. "
               "The robust signal is the dominance of the climatology predictor."),
        ("code", f'''f = T / "e02b_feature_importance.csv"
if f.exists():
    fi = pd.read_csv(f); fi = fi[fi.target.isin({t}) & (fi.lead == 1)]
    for (s, tg), g in fi.groupby(["setting", "target"]):
        top = g.nlargest(12, "importance_mean")
        fig, ax = plt.subplots(figsize=(6, 3.5)); ax.barh(top.feature[::-1], top.importance_mean[::-1], xerr=top.importance_std[::-1])
        ax.set_title(f"{{s}} · {{tg}} · lead 1 ({{g.family.iloc[0]}})"); ax.set_xlabel("score decrease when permuted")
        nb.save_fig(fig, ctx, f"nb_importance_{{s}}_{{tg}}"); plt.show()
else:
    print("Feature importance pending (needs model selection).")'''),
    ]


BOOKS["04_Rainfall_Prediction"] = nbk(
    "04 · Rainfall Prediction (occurrence and amount)",
    "Forecast daily rain occurrence and amount at 1–7-day leads for the four sites, under idealised and operational data "
    "latency, and compare with climatology, persistence and archived ECMWF/GFS forecasts.",
    "scikit-learn 1.9.1, xgboost 3.4.1 (CUDA on Colab T4); `src/solarintel/forecast.py`, `experiments/e02_forecast.py`, `e02b_feature_importance.py`.",
    [("md", FC_MD), ("code", FC_RUN)] + fc_results(["occ", "amt"], "rainfall") +
    [("md", "## Archived NWP comparison on identical days (ECMWF IFS archive starts 2024-02-04)"),
     ("code", '''f = T / "e02_forecast_metrics.csv"
if f.exists():
    mt = pd.read_csv(f); display(mt[(mt.setting == "matched_nwp_days") & mt.target.isin(["occ", "amt"]) & mt.lead.isin([1, 3])].round(3))''')],
    gpu=True)

BOOKS["05_Solar_Irradiance_Prediction"] = nbk(
    "05 · Solar Irradiance Prediction",
    "Forecast daily global horizontal irradiance (NASA POWER, MJ m⁻² d⁻¹) at 1–7-day leads; this drives the solar-energy "
    "budget of the irrigation scheduler. Note: POWER irradiance is one 1° cell for all four sites (not four independent series).",
    "As notebook 04 (shared pipeline; running either notebook completes both).",
    [("md", FC_MD), ("code", FC_RUN)] + fc_results(["rs"], "irradiance"), gpu=True)

# ------------------------------------------------------------------ 06 / 07 / 08
BOOKS["06_Rice_Water_Requirement"] = nbk(
    "06 · Rice Water Requirement",
    "Quantify seasonal irrigation requirements of Aus, Aman and Boro rice at four sites (2015–2025): crop "
    "evapotranspiration, effective rainfall, seepage and percolation, land preparation and gross irrigation, with the "
    "paddy water balance.",
    "`src/solarintel/sim.py` (paddy water balance), `paddy.py`, `config.py` (BAMIS calendars, FAO-56 Kc); `experiments/e03_requirements_sizing.py`.",
    [("md", r"""## Methodology
Crop evapotranspiration $ET_c = K_c\,ET_0$ with FAO-56 rice $K_c$ (1.05 / 1.20 / 0.90→0.60) over BAMIS stage lengths.
Daily paddy water balance (ponded or unsaturated root zone, $Z_r=0.5$ m, D-2A-004):
$$W_{t+1}=W_t+P_t+I_t\,\eta_{app}-ET_{c,t}K_s-SP_t-RO_t,$$
seepage + percolation $SP=3$ mm d⁻¹ when ponded (scenario 1.5–5), runoff $RO$ above the 150-mm bund, application efficiency $\eta_{app}=0.80$.
Requirements are computed with unconstrained supply (AWD rule and fixed schedule) for all years; they are descriptive, not forecasts."""),
     ("code", '''if not (T / "e03_requirements_all.csv").exists():
    nb.run_step(ctx, ["experiments/e03_requirements_sizing.py"], "e03_sizing")
req = pd.read_csv(T / "e03_requirements_all.csv")
print("strategies:", req.strategy.unique(), "| rows:", len(req))
med = pd.read_csv(T / "e03_requirements_median.csv"); display(med.round(0))'''),
     ("code", '''a = req[req.strategy == "AWD"]
fig, ax = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
for x, sn in zip(ax, ["Aus", "Aman", "Boro"]):
    g = a[a.season == sn].groupby("year")[["etc_mm", "eff_rain_mm", "perc_mm", "gross_total_mm"]].median()
    g.plot(ax=x, marker="o", lw=1, legend=(sn == "Aus")); x.set_title(sn); x.set_ylabel("mm per season")
nb.save_fig(fig, ctx, "nb06_requirements_by_year"); plt.show()'''),
     ("md", "## Water-balance closure check\nFor every site-season-year the seasonal inputs minus outputs must equal the change in storage."),
     ("code", '''# paddy.step returns the daily residual (h+W)_end-(h+W)_start-(P+I-R-ETa-Dp); simulate() exports its seasonal maximum
print("max |daily water-balance residual| over", len(req), "site-season-year-strategy runs (mm, CSV rounded to 1e-3):",
      req.balance_err_max.abs().max())
assert req.balance_err_max.abs().max() < 1e-3
print("Daily-step closure is also unit-tested: tests/test_physics.py::test_water_balance_closes (property-based).")'''),
     ])

BOOKS["07_Solar_Panel_Sizing"] = nbk(
    "07 · Solar Panel Sizing",
    "Size the PV array (number of 400-W modules, kWp) and matched pump for 1 ha per site and season using training years "
    "2015–2021 only, and compare with the conventional analytical method; examine sensitivity to groundwater depth.",
    "pvlib (CEC module database), `src/solarintel/pv.py`, `sizing.py`, `pump.py`; `experiments/e03_requirements_sizing.py`.",
    [("md", r"""## Methodology
PV chain: NASA POWER hourly GHI → Erbs decomposition → Perez transposition (tilt 24°, south) → Faiman cell temperature → CEC single-diode MPP (Jinko JKM400M-72L) → 7 % DC losses.
Analytical design: $P_{pv}=E_{hyd}/(\eta_{sub}\,PSH\,PR)$, $E_{hyd}=\rho g H V_d/3.6\times10^6$ kWh.
Simulation design (D-2A-005…008): the smallest $N$ such that 7-day cumulative PV-limited pump capacity meets the time-varying 7-day crop demand in ≥ 90 % of design-season windows (training years). Land preparation is evaluated separately (days needed).
**Open issue D-6B-005:** pump start-up power depends on the lookup-table resolution (see notebook 08); sizing used the 400-point table."""),
     ("code", '''sz = pd.read_csv(T / "e03_sizing.csv"); display(sz.round(2).head(12))
design = json.load(open(ROOT / "models/system_design.json")); display(pd.DataFrame(design).T)'''),
     ("code", '''fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
for sn, g in sz.groupby("season"):
    gg = g.groupby("gw_depth_m")[["kwp", "analytic_kwp"]].median()
    ax[0].plot(gg.index, gg.kwp, "o-", label=f"{sn} simulation"); ax[0].plot(gg.index, gg.analytic_kwp, "x--", label=f"{sn} analytical")
ax[0].set_xlabel("groundwater depth (m)"); ax[0].set_ylabel("PV array (kWp ha$^{-1}$)"); ax[0].legend(fontsize=7)
g12 = sz[sz.gw_depth_m == 12.0].pivot_table(index="site", columns="season", values="n_modules")
g12.plot.bar(ax=ax[1]); ax[1].set_ylabel("modules (400 W) at 12 m"); ax[1].tick_params(axis="x", rotation=0)
nb.save_fig(fig, ctx, "nb07_sizing"); plt.show()
print("min reliability over all sizing cases:", sz.reliability.min().round(3))'''),
     ])

BOOKS["08_Water_Pump_Simulation"] = nbk(
    "08 · Water Pump Simulation",
    "Simulate the PV-driven submersible pump (VFD) of the sized systems: pump/system curves, wire-to-water efficiency, "
    "minimum operating power, daily delivery, operating hours, specific energy, and infeasible operating conditions; "
    "verify energy conservation. No physical pump was operated.",
    "`src/solarintel/pump.py`, `sizing.py`; `experiments/e03b_pump_simulation.py`.",
    [("md", r"""## Methodology
Affinity-law pump curve $H_p(Q,n)=H_0n^2-aQ^2$, system curve $H_s(Q)=H_{static}+kQ^2$, operating point $H_p=H_s$:
$Q(n)=\sqrt{(H_0n^2-H_{static})/(a+k)}$; flow exists only if $H_0 n^2>H_{static}$.
Electrical input $P_{in}=\rho g Q H/(\eta_p\eta_{motor}\eta_{vfd})$, $\eta_p$ parabolic about the best-efficiency point."""),
     ("code", '''nb.run_step(ctx, ["experiments/e03b_pump_simulation.py"], "e03b_pump")
mp = pd.read_csv(T / "e03b_min_operating_power.csv"); display(mp.round(2))
fe = pd.read_csv(T / "e03b_head_feasibility.csv"); display(fe)
assert fe.energy_conservation_ok.all(), "pump drew more energy than the PV array produced"'''),
     ("code", '''cv = pd.read_csv(T / "e03b_pump_curves.csv"); c = cv[cv.site == "Niamatpur"]
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
for gw, g in c.groupby("gw_depth_m"):
    ax[0].plot(g.p_in_w / 1000, g.q_m3h, label=f"water table {gw:.0f} m"); ax[1].plot(g.q_m3h, g.wire_to_water_eff, label=f"{gw:.0f} m")
ax[0].set_xlabel("electrical input (kW)"); ax[0].set_ylabel("flow (m$^3$ h$^{-1}$)"); ax[0].legend(fontsize=8)
ax[1].set_xlabel("flow (m$^3$ h$^{-1}$)"); ax[1].set_ylabel("wire-to-water efficiency")
ax[0].set_title("Design pump (12 m) - 25 m water table infeasible (static head > shut-off head)")
nb.save_fig(fig, ctx, "nb08_pump_curves"); plt.show()'''),
     ("code", '''op = pd.read_csv(T / "e03b_operation_summary.csv")
fig, ax = plt.subplots(1, 3, figsize=(12, 3.4))
for s, g in op.groupby("site"):
    ax[0].plot(g.month, g.volume_m3_mean, "o-", lw=1, label=s); ax[1].plot(g.month, g.operating_hours_mean, "o-", lw=1); ax[2].plot(g.month, g.specific_energy_kwh_m3, "o-", lw=1)
ax[0].set_ylabel("mean daily volume (m$^3$)"); ax[1].set_ylabel("operating hours"); ax[2].set_ylabel("kWh m$^{-3}$"); ax[0].legend(fontsize=7)
for a in ax: a.set_xlabel("month")
nb.save_fig(fig, ctx, "nb08_daily_operation"); plt.show()'''),
     ("md", "## Known limitation (DECISION_LOG D-6B-005, open)\nThe model has no no-flow shaft power, so the start-up threshold depends on the 400-point lookup table; "
            "pumping hours are therefore uncertain. Values above are reported with this caveat until the author decides the fix."),
     ])

# ------------------------------------------------------------------ 09 / 10
BOOKS["09_SS_MPC_Optimization"] = nbk(
    "09 · SS-MPC Irrigation Scheduling",
    "Evaluate the scenario-based solar-constrained stochastic MPC (SS-MPC) against fixed-schedule, conventional AWD and "
    "rainfall-aware AWD under identical physics, pump, PV, soil and initial state: tuning on 2022–2023, single frozen "
    "test on 2024–2025, all-years secondary evaluation, NWP-driven arm, sensitivity, ablation and groundwater caps.",
    "`src/solarintel/mpc.py` (scipy linprog), `scenarios.py`, `sim.py`, `harness.py`; `experiments/e04_scheduling.py`.",
    [("md", r"""## Methodology
At each day the controller solves a linear programme over a 7-day horizon and $S$ forecast scenarios (analog pool from out-of-fold forecast errors):
$$\min_{I}\ \sum_{t}I_t+\lambda\sum_{s,t}u_{s,t}\quad\text{s.t. } W_{s,t+1}=W_{s,t}+P_{s,t}+\eta I_t-ET_{s,t}-SP,\ \ W_{s,t}+u_{s,t}\ge W^{min}_t,\ \ 0\le I_t\le C_{s,t},$$
where $C_{s,t}$ is the PV-limited pump capacity forecast from irradiance. Only the first decision is applied (receding horizon).
Perfect-information MPC (oracle) is a labelled reference bound, not a deployable strategy."""),
     ("code", '''# Resumable: every section is cached under a provenance stamp (D-6B-008); completed sections are reloaded, not re-run.
nb.run_step(ctx, ["experiments/e04_scheduling.py"], "e04_scheduling", tail=8)
print(json.load(open(ROOT / "models/scheduler_config.json"))["chosen"])'''),
     ("md", "## Frozen test 2024-2025 (configuration fixed on validation before the test was run)"),
     ("code", '''S = ROOT / "results/scheduling"
test = pd.read_csv(S / "test_runs.csv")
display(pd.read_csv(T / "e06_strategy_summary_test.csv").round(2))
fig, ax = plt.subplots(1, 3, figsize=(12, 3.6), sharey=False)
order = ["FIXED", "AWD", "RAIN-AWARE", "SS-MPC", "ORACLE"]
for a, sn in zip(ax, ["Aus", "Aman", "Boro"]):
    g = test[test.season == sn]
    a.boxplot([g[g.strategy == st].pumped_m3 for st in order], tick_labels=order); a.set_title(sn); a.tick_params(axis="x", rotation=45)
ax[0].set_ylabel("seasonal pumped volume (m$^3$ ha$^{-1}$)")
nb.save_fig(fig, ctx, "nb09_test_pumped_by_strategy"); plt.show()'''),
     ("md", "## All years 2015-2025 (secondary evaluation; out-of-sample forecasts, pool excludes the evaluated year)"),
     ("code", '''al = pd.read_csv(S / "allyears_runs.csv")
p = al.pivot_table(index=["site", "season", "year"], columns="strategy", values="pumped_m3")
d = (100 * (p["SS-MPC"] - p["AWD"]) / p["AWD"]).rename("d_pct").reset_index()
fig, ax = plt.subplots(figsize=(7, 3.6))
for sn, g in d.groupby("season"): ax.scatter(g.year + {"Aus": -0.2, "Aman": 0, "Boro": 0.2}[sn], g.d_pct, s=14, label=sn)
ax.axhline(0, color="k", lw=0.8); ax.set_ylabel("SS-MPC vs AWD pumped (%)"); ax.legend(fontsize=8)
nb.save_fig(fig, ctx, "nb09_allyears_paired_diff"); plt.show()'''),
     ("md", "## Sensitivity, ablation, groundwater cap"),
     ("code", '''sv = pd.read_csv(T / "e06_sensitivity_summary.csv").sort_values("median_d_pumped_pct")
fig, ax = plt.subplots(figsize=(7, 5)); ax.barh(sv.scenario, sv.median_d_pumped_pct); ax.axvline(0, color="k", lw=0.8)
ax.set_xlabel("median paired difference SS-MPC - AWD (%)"); nb.save_fig(fig, ctx, "nb09_sensitivity"); plt.show()
display(pd.read_csv(T / "e06_ablation_summary.csv"))
cap = pd.read_csv(S / "cap_runs.csv"); display(cap.groupby(["season", "strategy"])[["pumped_m3", "budget_m3", "unmet_demand_mm", "stress_days"]].mean().round(1))'''),
     ])

BOOKS["10_Statistical_Validation"] = nbk(
    "10 · Statistical Validation",
    "Test hypotheses H1–H4 with the pre-registered procedures: forecast skill confidence intervals (block bootstrap), "
    "paired SS-MPC vs AWD differences with cluster bootstrap by season-year and a 5-mm non-inferiority margin; "
    "sensitivity, uncertainty, ablation and computational-performance summaries.",
    "numpy, pandas; inputs from notebooks 04–09.",
    [("md", r"""## Methods (research/PROTOCOL.md §3)
H3: median paired difference $\Delta_i = V^{SS\text{-}MPC}_i-V^{AWD}_i$ over site-season cases; 95 % CI by cluster bootstrap over season-years (sites in the same season-year are not independent); success if the upper bound < 0 and the unmet-demand difference CI upper bound ≤ 5 mm. Equivalence is never inferred from non-significance."""),
     ("code", '''nb.run_step(ctx, ["experiments/e06_statistics.py"], "e06_statistics", tail=12)
H = json.load(open(T / "e06_hypotheses.json"))
summary = pd.DataFrame([{"hypothesis": k, "statement": H[k]["statement"],
                         "supported": H[k].get("supported", H[k].get("supported_all_leads"))} for k in ("H1", "H2", "H4", "H5")])
display(summary); print("pending:", H["pending"]); print("conservation (test):", H["conservation_test"])'''),
     ("md", "## H2 - archived ECMWF vs operational ML (paired Brier difference, block bootstrap)"),
     ("code", '''display(pd.read_csv(T / "e06_h2_ecmwf_vs_ml.csv"))'''),
     ("md", "## H3 - SS-MPC vs AWD per season (the 2-season-year test is descriptive; the all-years analysis carries inference)"),
     ("code", '''h3 = pd.read_csv(T / "e06_h3_ssmpc_vs_awd.csv"); display(h3)
print(H["H3"]["limitation"])'''),
     ("md", "## H5 - LLM (automatic evaluation; no expert review)"),
     ("code", '''display(pd.read_csv(T / "e06_h5_llm_by_type.csv")); print({k: H["H5"][k] for k in ("numeric_unit_consistency", "citation_correctness", "factual_accuracy", "supported")})'''),
     ])

BOOKS["11_LLM_RAG_Evaluation"] = nbk(
    "11 · Grounded LLM (RAG + tool calling) Evaluation",
    "Evaluate Qwen2.5-1.5B-Instruct as a bilingual (English/Bangla) advisory layer that must take every number from the "
    "simulation engine through tools and cite retrieved documents: tool-call success, numeric-unit consistency, "
    "hallucinated quantities, factual accuracy, citation correctness, abstention, language, latency. "
    "This is an automatic evaluation, not expert agronomic validation.",
    "transformers 5.24.0, torch 2.14.1+cu130 (Colab T4, **float16**, D-001), scikit-learn TF-IDF retriever; `src/solarintel/advisor.py`, `experiments/e05_llm.py`.",
    [("md", "Model: `Qwen/Qwen2.5-1.5B-Instruct`, revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`, weights SHA-256 verified. "
            "GPU/FP16 results are **not** claimed to equal the original CPU/BF16 configuration. Runs append to `results/llm/runs.jsonl`; completed (question, language) pairs are skipped on resume."),
     ("code", '''need = [ROOT / "results/scheduling/test_traces.pkl", ROOT / "results/tables/e03_sizing.csv", ROOT / "models/system_design.json"]
print({p.name: p.exists() for p in need})
if all(p.exists() for p in need) and ctx["gpu"]:
    nb.run_step(ctx, ["experiments/e05_llm.py"], "e05_llm", env={"SI_LLM_DEVICE": "cuda", "SI_LLM_DTYPE": "float16"})
else:
    print("LLM evaluation pending: needs scheduling outputs (notebook 09) and the T4 GPU.")'''),
     ("code", '''f = ROOT / "results/llm/runs.jsonl"
if f.exists():
    r = pd.read_json(f, lines=True)
    r["numeric_ok"] = r.check.apply(lambda c: c["numeric_ok"]); r["citation_ok"] = r.check.apply(lambda c: c["citation_ok"])
    s = r.groupby(["type", "lang"]).agg(n=("qid", "size"), correct=("correct", "mean"), numeric_ok=("numeric_ok", "mean"),
                                         citation_ok=("citation_ok", "mean"), regenerated=("regenerated", "mean"), sec=("seconds", "median"))
    display(s.round(3)); s.to_csv(T / "nb11_llm_summary.csv")
    print("device/dtype used:", r.llm_config.iloc[0])'''),
     ], gpu=True)

BOOKS["12_Final_Research_Results"] = nbk(
    "12 · Final Research Results",
    "Collect every verified result table into one Excel workbook and CSV set, list all figures (PNG + SVG), and record "
    "provenance (dataset hashes, configurations, logs) so that each number in the thesis traces to its source.",
    "pandas, openpyxl.",
    [("code", '''import glob, hashlib
tabs = sorted(glob.glob(str(T / "*.csv")))
out = ROOT / "results" / "Solar_Intelligence_Results.xlsx"
with pd.ExcelWriter(out, engine="openpyxl") as xw:
    idx = []
    for i, f in enumerate(tabs):
        df = pd.read_csv(f); sheet = f"T{i:02d}_" + Path(f).stem[:26]
        df.to_excel(xw, sheet_name=sheet[:31], index=False)
        idx.append({"sheet": sheet[:31], "csv": str(Path(f).relative_to(ROOT)), "rows": len(df), "sha256": hashlib.sha256(Path(f).read_bytes()).hexdigest()})
    pd.DataFrame(idx).to_excel(xw, sheet_name="Index", index=False)
print(out, len(tabs), "tables")'''),
     ("code", '''figs = sorted(glob.glob(str(FIG / "*.png")))
fi = pd.DataFrame({"png": [Path(f).name for f in figs], "svg_exists": [Path(f).with_suffix(".svg").exists() for f in figs]})
display(fi); fi.to_csv(T / "nb12_figure_index.csv", index=False)'''),
     ("code", '''prov = {"frozen_processed": json.load(open(ROOT / "datasets/metadata/processed_freeze_sha256.json"))["files"],
        "forecast_selection": json.load(open(ROOT / "models/forecast_selection.json")) if (ROOT / "models/forecast_selection.json").exists() else None,
        "system_design": json.load(open(ROOT / "models/system_design.json")),
        "decision_log_entries": [l.strip("# ").strip() for l in open(ROOT / "docs/DECISION_LOG.md", encoding="utf-8") if l.startswith("## ")]}
json.dump(prov, open(ROOT / "results" / "provenance.json", "w"), indent=1); print(json.dumps(prov["decision_log_entries"], indent=1))'''),
     ])

for name, book in BOOKS.items():
    nbf.write(book, OUT / f"{name}.ipynb")
print(len(BOOKS), "notebooks written to", OUT)
