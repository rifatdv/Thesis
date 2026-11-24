"""E01: rolling-origin evaluation of rainfall and irradiance forecasts (test years 2015-2025).
Output: results/e01_forecasts.pkl (all predictions), results/tables/e01_*.csv
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from solarintel.forecast import SEED, rolling_origin  # noqa: E402
from solarintel.weather import power_daily  # noqa: E402

TEST_YEARS = list(range(2015, 2026))

if __name__ == "__main__":
    t0 = time.time()
    df = power_daily()
    fc = rolling_origin(df, TEST_YEARS)
    (ROOT / "results").mkdir(exist_ok=True)
    fc.to_pickle(ROOT / "results" / "e01_forecasts.pkl")
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    json.dump({"experiment": "e01_forecast", "test_years": TEST_YEARS, "seed": SEED, "git": rev,
               "rows": len(fc), "runtime_s": round(time.time() - t0, 1),
               "data": "data/raw/nasa_power/power_daily_2001_2025.json"},
              open(ROOT / "results" / "e01_manifest.json", "w"), indent=1)
    print("done", len(fc), round(time.time() - t0), "s")
