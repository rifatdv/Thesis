"""Architecture, workflow and methodology diagrams (vector-like PNGs at 220 dpi)."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "results" / "figures"; F.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"]})
C = {"data": "#DCEBF7", "model": "#FBE5D6", "dec": "#FFF2CC", "eval": "#E2F0D9", "llm": "#EADCF4", "io": "#EEEEEE"}


def box(ax, x, y, w, h, t, kind, fs=7.6, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.8", fc=C[kind], ec="0.3", lw=0.8))
    ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal")


def arr(ax, a, b, ls="-"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=9, lw=0.9, color="0.25", linestyle=ls,
                                 shrinkA=1, shrinkB=1))


# ---------------- architecture
fig, ax = plt.subplots(figsize=(10, 6.2)); ax.set_xlim(0, 100); ax.set_ylim(0, 64); ax.axis("off")
layers = [(56, "1. Data layer"), (42, "2. Modelling layer"), (28, "3. Decision layer"), (14.5, "4. Evaluation layer"), (2, "5. Advisory layer")]
for y, t in layers:
    ax.text(0.5, y + 6.9, t, fontsize=8.5, fontweight="bold", color="0.3", bbox=dict(fc="white", ec="none", pad=0.6), zorder=5)
for i, t in enumerate(["NASA POWER\n(hourly, daily)", "CHIRPS v3\n(monthly)", "ERA5 / ERA5-Land\n(Open-Meteo)",
                       "SoilGrids 2.0\n(texture, BD, SOC)", "Archived NWP\n(ECMWF, GFS)", "BAMIS calendars,\nFAO-56, CEC module"]):
    box(ax, 1 + i * 16.5, 56, 15, 6, t, "data")
for i, t in enumerate(["FAO-56 ET₀,\nKc(t)", "Paddy water\nbalance (h, W)", "PV model\n(pvlib, CEC)", "VFD pump\n(affinity laws)",
                       "ML forecasts\n(latency-aware)", "Analog-ensemble\nscenarios"]):
    box(ax, 1 + i * 16.5, 42, 15, 6, t, "model")
box(ax, 1, 28, 31.5, 6.5, "System sizing\n(analytical vs simulation-based)", "dec")
box(ax, 34.5, 28, 31.5, 6.5, "Baselines: fixed schedule, AWD,\nrainfall-aware irrigation", "dec")
box(ax, 68, 28, 31, 6.5, "Proposed SS-MPC\n(two-stage stochastic LP, HiGHS)", "dec", bold=True)
box(ax, 1, 14.5, 48, 6.5, "Season simulator: identical physics, capacity and budget limits,\nhourly pump operation, mass-balance checks", "eval")
box(ax, 51, 14.5, 48, 6.5, "Metrics and statistics: water, unmet demand, stress, energy,\nsolar use; cluster bootstrap; sensitivity; ablation", "eval")
box(ax, 1, 2, 31.5, 6.5, "Retrieval over verified\ndocuments (TF-IDF)", "llm")
box(ax, 34.5, 2, 31.5, 6.5, "Local LLM (Qwen2.5-1.5B)\nwith structured tool calls", "llm")
box(ax, 68, 2, 31, 6.5, "Numeric-unit and citation\nvalidator (EN/BN)", "llm")
for i in range(6):
    arr(ax, (8.5 + i * 16.5, 56), (8.5 + i * 16.5, 48))
for x in (8.5, 25, 41.5, 58, 74.5, 91):
    arr(ax, (x, 42), (min(max(x, 16), 84), 34.5))
arr(ax, (50, 28), (25, 21)); arr(ax, (83, 28), (25, 21)); arr(ax, (16, 28), (25, 21)); arr(ax, (49, 17.7), (51, 17.7))
arr(ax, (83, 28), (50, 8.5), ls="--"); arr(ax, (32.5, 5.2), (34.5, 5.2)); arr(ax, (66, 5.2), (68, 5.2))
fig.savefig(F / "fig_architecture.png", dpi=220, bbox_inches="tight"); plt.close(fig)

# ---------------- SS-MPC workflow
fig, ax = plt.subplots(figsize=(10, 4.6)); ax.set_xlim(-2, 100); ax.set_ylim(0, 46); ax.axis("off")
steps = [(1, 34, "End of day t−1:\nissue forecasts for t…t+6\n(only published data)", "model"),
         (21, 34, "Analog ensemble:\nS = 20 rainfall and\ncapacity scenarios", "model"),
         (41, 34, "Read state (h, W),\ncrop stage, Lmin(j),\nbudget left", "io"),
         (61, 34, "Solve two-stage\nstochastic LP\n(non-anticipative v₀)", "dec"),
         (81, 34, "Stress probability π;\nif π ≥ π* and capacity\nbinding: use full sun", "dec"),
         (61, 14, "Deliver min(v₀, Cₜ, Vleft);\npump hours and energy\nfrom hourly flow", "eval"),
         (41, 14, "Advance water balance\n(infiltration, overflow,\nETa, percolation)", "eval"),
         (21, 14, "Record fluxes, metrics,\nflags and reasons", "eval"),
         (1, 14, "Advisory (EN/BN):\ntool call → validated\nexplanation", "llm")]
for x, y, t, k in steps:
    box(ax, x, y, 17.5, 9, t, k, fs=7.4)
for a, b in [((18.5, 38.5), (21, 38.5)), ((38.5, 38.5), (41, 38.5)), ((58.5, 38.5), (61, 38.5)), ((78.5, 38.5), (81, 38.5)),
             ((89.75, 34), (78.5, 23)), ((61, 18.5), (58.5, 18.5)), ((41, 18.5), (38.5, 18.5)), ((21, 18.5), (18.5, 18.5))]:
    arr(ax, a, b)
arr(ax, (49.75, 14), (49.75, 4)); ax.text(51, 6.5, "next day t+1 (receding horizon)", fontsize=7.4, style="italic")
ax.plot([49.75, -0.5, -0.5], [4, 4, 38.5], color="0.25", ls="--", lw=0.9)
arr(ax, (-0.5, 38.5), (1, 38.5), ls="--")
fig.savefig(F / "fig_workflow.png", dpi=220, bbox_inches="tight"); plt.close(fig)

# ---------------- research methodology flowchart
fig, ax = plt.subplots(figsize=(10, 3.6)); ax.set_xlim(0, 100); ax.set_ylim(0, 34); ax.axis("off")
st = ["Literature review\n& protocol\n(pre-registered)", "Data acquisition\n2015–2025\n(logged, checksummed)",
      "Preprocessing\n& EDA\n(harmonise, QC)", "ML training\ntrain 2015–21\nvalidate 2022–23",
      "Physical models\n& sizing\n(training years)", "Scheduler design\n& tuning\n(validation years)",
      "Frozen test\n2024–2025\n(single evaluation)", "Advisory LLM\nevaluation\n(EN/BN test set)"]
for i, t in enumerate(st):
    x = 1 + (i % 4) * 25; y = 19 if i < 4 else 2
    box(ax, x, y, 22, 12, t, ["data", "data", "data", "model", "model", "dec", "eval", "llm"][i], fs=7.6)
for i in range(3):
    arr(ax, (23 + i * 25, 25), (26 + i * 25, 25)); arr(ax, (23 + i * 25, 8), (26 + i * 25, 8))
arr(ax, (87, 19), (12, 14))
fig.savefig(F / "fig_methodology.png", dpi=220, bbox_inches="tight"); plt.close(fig)
print("diagrams written")
