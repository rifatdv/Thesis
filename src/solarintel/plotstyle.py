"""Shared figure style (Okabe–Ito colour-blind-safe palette), serif fonts matching the thesis."""
import matplotlib as mpl

COL = {
    "rain": "#56B4E9", "et0": "#D55E00", "solar": "#E69F00", "obs": "#0072B2", "era5": "#009E73",
    "power": "#CC79A7", "nwp": "#D55E00", "site": "#CC0000",
    "clim": "#000000", "persist": "#999999", "logit": "#56B4E9", "ridge": "#56B4E9", "rf": "#0072B2", "xgb": "#D55E00",
    "ecmwf": "#009E73", "gfs": "#CC79A7",
    "FIXED": "#999999", "AWD": "#56B4E9", "RAIN-AWARE": "#009E73", "SS-MPC": "#D55E00", "ORACLE": "#CC79A7",
    "Aus": "#E69F00", "Aman": "#009E73", "Boro": "#0072B2",
}


def style():
    mpl.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"], "font.size": 9,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                         "grid.alpha": 0.25, "grid.linewidth": 0.5, "savefig.bbox": "tight", "legend.frameon": False})
