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


# ---------------- architecture (arrows follow the real data flow of the code; layer names in a left margin)
fig, ax = plt.subplots(figsize=(10.5, 7.0)); ax.set_xlim(-13, 100); ax.set_ylim(0, 73); ax.axis("off")
for y, t in [(66, "Data"), (56.8, "Frozen\ninputs"), (45, "Modelling"), (31.3, "Decision"), (17.8, "Evaluation"), (5.3, "Advisory")]:
    ax.text(-12.5, y, t, fontsize=8.5, fontweight="bold", color="0.3", va="center")
for i, t in enumerate(["NASA POWER\n(hourly, daily)", "CHIRPS v3\n(monthly)", "ERA5 / ERA5-Land\n(Open-Meteo)",
                       "SoilGrids 2.0\n(texture, BD, SOC)", "Archived NWP\n(ECMWF, GFS)", "BAMIS calendars,\nFAO-56, CEC module"]):
    box(ax, 1 + i * 16.5, 63, 15, 6, t, "data")
    arr(ax, (8.5 + i * 16.5, 63), (8.5 + i * 16.5, 59))
box(ax, 1, 55, 97.5, 3.6, "Harmonised site datasets 2015–2025, frozen with SHA-256 manifest  ·  "
    "train 2015–21 | validation 2022–23 | test 2024–25", "io", fs=7.4)
for i, t in enumerate(["FAO-56 ET₀,\nKc(t)", "Paddy water\nbalance (h, W)", "PV model\n(pvlib, CEC)", "VFD pump\n(explicit start-up)",
                       "ML forecasts\n(latency-aware)", "Analog-ensemble\nscenarios"]):
    box(ax, 1 + i * 16.5, 42, 15, 6, t, "model")
    arr(ax, (8.5 + i * 16.5, 55), (8.5 + i * 16.5, 48))
ax.plot([8.5, 91], [39.5, 39.5], color="0.25", lw=0.9)                    # model bus
for i in range(6):
    ax.plot([8.5 + i * 16.5] * 2, [42, 39.5], color="0.25", lw=0.9)
box(ax, 1, 28, 31.5, 6.5, "System sizing\n(analytical vs simulation-based)", "dec")
box(ax, 34.5, 28, 31.5, 6.5, "Baselines: fixed schedule, AWD,\nrainfall-aware irrigation", "dec")
box(ax, 68, 28, 31, 6.5, "Proposed SS-MPC\n(two-stage stochastic LP, HiGHS)", "dec", bold=True)
for x in (16.75, 50.25, 83.5):
    arr(ax, (x, 39.5), (x, 34.5))
box(ax, 1, 14.5, 48, 6.5, "Season simulator: identical physics, capacity and budget limits,\n"
    "hourly pump operation, mass-balance checks", "eval")
box(ax, 51, 14.5, 48, 6.5, "Metrics and statistics: water, unmet demand, stress, energy,\n"
    "solar use; block/cluster bootstrap; sensitivity; ablation", "eval")
for x0, x1 in ((16.75, 12), (50.25, 25), (83.5, 40)):
    arr(ax, (x0, 28), (x1, 21))
arr(ax, (49, 17.7), (51, 17.7))
box(ax, 1, 2, 31.5, 6.5, "Retrieval over verified\ndocuments (TF-IDF)", "llm")
box(ax, 34.5, 2, 31.5, 6.5, "Qwen2.5-1.5B-Instruct, tool calls\n(evaluated on T4 GPU, FP16)", "llm")
box(ax, 68, 2, 31, 6.5, "Numeric-unit and citation\nvalidator (EN/BN)", "llm")
arr(ax, (45, 14.5), (45, 8.5), ls="--"); ax.text(46, 10.8, "engine outputs via tools", fontsize=6.8, style="italic", color="0.3")
arr(ax, (32.5, 5.2), (34.5, 5.2)); arr(ax, (66, 5.2), (68, 5.2))
fig.savefig(F / "fig_architecture.png", dpi=300, bbox_inches="tight"); fig.savefig(F / "fig_architecture.svg", bbox_inches="tight"); plt.close(fig)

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
fig.savefig(F / "fig_workflow.png", dpi=300, bbox_inches="tight"); fig.savefig(F / "fig_workflow.svg", bbox_inches="tight"); plt.close(fig)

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
fig.savefig(F / "fig_methodology.png", dpi=300, bbox_inches="tight"); fig.savefig(F / "fig_methodology.svg", bbox_inches="tight"); plt.close(fig)
print("diagrams written")
