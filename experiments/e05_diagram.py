"""Framework diagram of Solar Intelligence (methodology figure)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
plt.rcParams.update({"font.family": "serif", "font.size": 8})
fig, ax = plt.subplots(figsize=(9.6, 6.0))
ax.set_xlim(0, 100); ax.set_ylim(0, 66); ax.axis("off")

LAYER = {"data": "#DCEBF7", "model": "#FBE5D6", "decide": "#FFF2CC", "out": "#E2F0D9", "llm": "#EADCF4"}


def box(x, y, w, h, text, kind, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                fc=LAYER[kind], ec="0.25", lw=0.8))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=6.9,
            fontweight="bold" if bold else "normal", wrap=True)


def arrow(x0, y0, x1, y1, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle=style, mutation_scale=9, lw=0.9,
                                 color="0.2", linestyle=ls, shrinkA=1, shrinkB=1))


# Layer titles
for y, t in [(61.5, "1  Data (public, logged, checksummed)"), (47.0, "2  Physical & statistical models"),
             (30.6, "3  Decision engine"), (12.6, "4  Outputs and evaluation")]:
    ax.text(0.5, y, t, fontsize=8.5, fontweight="bold", color="0.25")
# Data
box(1, 52, 22, 7.5, "NASA POWER daily+hourly\n2001–2025 (weather, irradiance)", "data")
box(26, 52, 17, 7.5, "ERA5 (Open-Meteo)\nrainfall cross-check", "data")
box(46, 52, 17, 7.5, "SoilGrids 2.0\nclay soil properties", "data")
box(66, 52, 15, 7.5, "FAO-56, BRRI\ncrop calendars", "data")
box(84, 52, 15, 7.5, "Scenarios: aquifer\nhead, η, S+P, PV", "data")
# Models
box(1, 35, 18, 9, "ML forecasts (RF/XGB)\nrain occurrence, amount,\nirradiance; lead 1–7 d", "model")
box(21.5, 35, 15, 9, "FAO-56 PM ET$_0$\nK$_c$(t) rice curve", "model")
box(39, 35, 19, 9, "Paddy water balance\nS: ponding / perched\nwater table, S+P, bund", "model")
box(60.5, 35, 18, 9, "PV (pvlib): Erbs, Perez,\nFaiman, PVWatts DC", "model")
box(81, 35, 18, 9, "Solar pump: TDH, η$_{ww}$,\nmin load → daily\npumpable volume V$_{max}$", "model")
# Decision
box(18, 18, 44, 10.5, "SA-MPC (proposed): daily 7-day LP\nmin water + stress + overflow s.t. water balance, PV-limited\n"
    "volume, refill target, withdrawal cap; climatological\nterminal buffer; opportunistic pumping", "decide", bold=False)
box(66, 18, 33, 10.5, "Baselines under identical physics:\nCF, fixed interval, AWD, rain-aware AWD;\n"
    "perfect-foresight ORACLE (upper bound)", "decide")
# Outputs
box(1, 2, 24, 8, "Irrigation action, volume,\ntiming, deficit flags & reasons", "out")
box(28, 2, 22, 8, "Grounded bilingual\nexplanation + number checker", "llm")
box(53, 2, 22, 8, "Metrics: m$^3$, kWh, solar use,\nviolation days, ET deficit", "out")
box(78, 2, 21, 8, "Statistics: rolling-origin,\nWilcoxon, sweeps, sensitivity", "out")
# arrows data->models
arrow(12, 52, 10, 44); arrow(12, 52, 29, 44); arrow(12, 52, 69, 44)
arrow(55, 52, 48, 44); arrow(73, 52, 29, 44); arrow(73, 52, 48, 44); arrow(91, 52, 90, 44); arrow(91, 52, 48, 44)
arrow(79.2, 39.5, 80.4, 39.5, style="-|>")
# models->decision
arrow(10, 35, 30, 28.5); arrow(29, 35, 35, 28.5); arrow(48, 35, 44, 28.5); arrow(90, 35, 56, 28.5)
arrow(48, 35, 80, 28.5, ls="--"); arrow(90, 35, 85, 28.5, ls="--")
# decision->outputs
arrow(30, 18, 13, 10); arrow(36, 18, 39, 10); arrow(50, 18, 64, 10); arrow(82, 18, 64, 10); arrow(75.6, 6, 77.4, 6)
arrow(25.6, 6, 27.4, 6)
fig.savefig(ROOT / "results" / "figures" / "fig_framework.pdf", bbox_inches="tight")
fig.savefig(ROOT / "results" / "figures" / "fig_framework.png", dpi=220, bbox_inches="tight")
