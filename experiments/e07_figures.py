"""Stage 11: regenerate the thesis figures (PNG 300 dpi + SVG) from the ORIGINAL plotting code of e00/e01/e03,
fed with the frozen processed data and the verified result tables, without re-running any experiment and without
writing to datasets/processed or models/.

- e00: architecture/workflow/methodology diagrams (standalone script).
- e01: the statistics + figure blocks are executed verbatim with `sites` read from the frozen CSVs (the frozen
  manifest is checked first); the regenerated e01 tables must equal the committed ones (checked by git diff).
- e03: the figure block is executed verbatim with req/siz/system read from results/tables and models/."""
import hashlib
import json
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "experiments"


def block(src: str, start: str, end: str) -> str:
    i, j = src.index(start), src.index(end)
    return src[i:j]


# frozen-data check
frz = json.load(open(ROOT / "datasets" / "metadata" / "processed_freeze_sha256.json"))["files"]
for n, v in frz.items():
    assert hashlib.sha256((ROOT / "datasets" / "processed" / n).read_bytes()).hexdigest() == v["sha256"], n

# ---------------- e00 diagrams
runpy.run_path(str(EXP / "e00_diagrams.py"), run_name="__main__")
print("e00 diagrams written")

# ---------------- e01 figures (+ the tables they are computed from)
e01 = (EXP / "e01_data.py").read_text(encoding="utf-8")
ns = {"__file__": str(EXP / "e01_data.py"), "__name__": "e01_figures"}
exec(compile(e01[: e01.index("# ---------------- processed tables + grid cells")], "e01_header", "exec"), ns)
import pandas as pd  # noqa: E402
sys.path.insert(0, str(ROOT / "src"))
from solarintel.acquire import SITES, slug  # noqa: E402
ns["sites"] = {s: pd.read_csv(ROOT / "datasets" / "processed" / f"daily_{slug(s)}.csv", index_col=0, parse_dates=True).rename_axis("time") for s in SITES}  # original index name
exec(compile(block(e01, "# ---------------- coverage / missing values", "# ---------------- registry append"), "e01_figs", "exec"), ns)
print("e01 figures written")

# ---------------- e03 figures
e03 = (EXP / "e03_requirements_sizing.py").read_text(encoding="utf-8")
ns3 = {"__file__": str(EXP / "e03_requirements_sizing.py"), "__name__": "e03_figures"}
exec(compile(e03[: e03.index("# ---------------- 1. unconstrained requirements")], "e03_header", "exec"), ns3)
ns3["req"] = pd.read_csv(ROOT / "results" / "tables" / "e03_requirements_all.csv")
ns3["siz"] = pd.read_csv(ROOT / "results" / "tables" / "e03_sizing.csv")
ns3["system"] = json.load(open(ROOT / "models" / "system_design.json"))
exec(compile(block(e03, "# ---------------- 3. figures", "print(summ.round(0)"), "e03_figs", "exec"), ns3)
print("e03 figures written")

# ---------------- regenerated tables must be unchanged
diff = subprocess.run(["git", "diff", "--stat", "--", "results/tables/e01_*.csv"], cwd=ROOT, capture_output=True, text=True).stdout
print("e01 tables changed vs committed:", diff.strip() or "none")
sys.exit(1 if diff.strip() else 0)
