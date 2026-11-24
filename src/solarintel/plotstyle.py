"""Shared matplotlib style for thesis figures (colour-blind-safe Okabe-Ito palette)."""
import matplotlib as mpl

COLORS = {
    "logit": "#999999", "rf": "#0072B2", "xgb": "#D55E00", "persist": "#009E73", "clim": "#000000",
    "CF": "#999999", "FI": "#E69F00", "AWD": "#56B4E9", "AWD-R": "#009E73", "SA-MPC": "#D55E00",
    "ORACLE": "#CC79A7",
    "Aus": "#E69F00", "Aman": "#009E73", "Boro": "#0072B2",
}


def style():
    mpl.rcParams.update({
        "font.family": "serif", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5, "savefig.bbox": "tight",
        "pdf.fonttype": 42,
    })
