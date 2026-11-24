"""E01 evaluation: forecast skill tables and figures from results/e01_forecasts.pkl."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.plotstyle import COLORS, style  # noqa: E402

fc = pd.read_pickle(ROOT / "results" / "e01_forecasts.pkl")
fc["month"] = fc["target_date"].dt.month
rows = []
for (t, m, k), g in fc.groupby(["target", "model", "lead"]):
    r = {"target": t, "model": m, "lead": k, "n": len(g)}
    if t == "occ":
        r["brier"] = np.mean((g.pred - g.obs) ** 2)
        r["auc"] = roc_auc_score(g.obs, g.pred)
    else:
        e = g.pred - g.obs
        r["mae"], r["rmse"], r["bias"], r["mse"] = e.abs().mean(), np.sqrt((e ** 2).mean()), e.mean(), (e ** 2).mean()
    rows.append(r)
m = pd.DataFrame(rows)
ref = m[m.model == "clim"].set_index(["target", "lead"])
m["skill_vs_clim"] = [
    1 - (r.brier if r.target == "occ" else r.mse) / (ref.loc[(r.target, r.lead), "brier"] if r.target == "occ"
                                                       else ref.loc[(r.target, r.lead), "mse"])
    for r in m.itertuples()]
pers = m[m.model == "persist"].set_index("lead")["mse"]
m["skill_vs_persist"] = [1 - r.mse / pers[r.lead] if r.target == "rs" else np.nan for r in m.itertuples()]
out = ROOT / "results" / "tables"
out.mkdir(parents=True, exist_ok=True)
m.round(4).to_csv(out / "e01_forecast_skill.csv", index=False)

# Year-wise bootstrap of lead-1 skill (resample test years) for uncertainty
rng = np.random.default_rng(20261124)
fc["year"] = fc["issue_date"].dt.year
boot = []
for t, best in [("occ", None), ("amt", None), ("rs", None)]:
    g1 = fc[(fc.target == t) & (fc.lead == 1)]
    for mdl in g1.model.unique():
        if mdl == "clim":
            continue
        a = g1[g1.model == mdl].set_index(["issue_date"])
        c = g1[g1.model == "clim"].set_index(["issue_date"])
        se_m = (a.pred - a.obs) ** 2
        se_c = (c.pred - c.obs) ** 2
        yrs = a.year.unique()
        sk = []
        for _ in range(2000):
            ys = rng.choice(yrs, len(yrs))
            num = sum(se_m[a.year == y].sum() for y in ys)
            den = sum(se_c[c.year == y].sum() for y in ys)
            sk.append(1 - num / den)
        boot.append({"target": t, "model": mdl, "lead": 1, "skill_p2.5": np.percentile(sk, 2.5),
                     "skill_p50": np.percentile(sk, 50), "skill_p97.5": np.percentile(sk, 97.5)})
pd.DataFrame(boot).round(4).to_csv(out / "e01_lead1_skill_bootstrap.csv", index=False)

# Seasonal (Aus/Aman/Boro months) lead-1 skill
season_of = {12: "Boro", 1: "Boro", 2: "Boro", 3: "Boro", 4: "Boro/Aus", 5: "Aus", 6: "Aus", 7: "Aus/Aman",
             8: "Aman", 9: "Aman", 10: "Aman", 11: "Aman"}
sea = {"Boro (Dec-Apr)": [12, 1, 2, 3, 4], "Aus (Apr-Jul)": [4, 5, 6, 7], "Aman (Jul-Nov)": [7, 8, 9, 10, 11]}
srows = []
for sname, months in sea.items():
    for t in ("occ", "amt", "rs"):
        g = fc[(fc.target == t) & (fc.lead == 1) & fc.month.isin(months)]
        cl = g[g.model == "clim"]
        cse = ((cl.pred - cl.obs) ** 2).mean()
        for mdl in g.model.unique():
            gg = g[g.model == mdl]
            se = ((gg.pred - gg.obs) ** 2).mean()
            srows.append({"season_window": sname, "target": t, "model": mdl, "score": se, "skill_vs_clim": 1 - se / cse,
                          "mae": (gg.pred - gg.obs).abs().mean()})
pd.DataFrame(srows).round(4).to_csv(out / "e01_seasonal_lead1.csv", index=False)

# Figure: skill vs lead
style()
fig, ax = plt.subplots(1, 3, figsize=(11, 3.4), sharex=True)
names = {"occ": "Rain occurrence (Brier skill)", "amt": "Rain amount (MSE skill)", "rs": "Daily irradiance (MSE skill)"}
for a, t in zip(ax, ["occ", "amt", "rs"]):
    for mdl in [x for x in m[m.target == t].model.unique() if x != "clim"]:
        d = m[(m.target == t) & (m.model == mdl)]
        a.plot(d.lead, d.skill_vs_clim, marker="o", ms=3.5, lw=1.6, color=COLORS[mdl], label=mdl.upper() if mdl != "persist" else "Persistence")
    a.axhline(0, color="0.4", lw=0.8, ls="--")
    a.set_title(names[t], fontsize=10)
    a.set_xlabel("Lead time (days)")
ax[0].set_ylabel("Skill vs. climatology")
ax[2].legend(frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(ROOT / "results" / "figures" / "fig_forecast_skill.pdf")
fig.savefig(ROOT / "results" / "figures" / "fig_forecast_skill.png", dpi=200)
print(m[m.lead.isin([1, 3, 7])].round(3).to_string())
print(pd.DataFrame(boot).round(3).to_string())
