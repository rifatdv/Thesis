"""Reproducibility check of preprocessing: rebuild every site table from datasets/raw with the verified code
(solarintel.data.build_site) in memory and compare byte-for-byte (SHA-256 of the CSV serialisation) with the frozen
datasets/processed files. Never writes to datasets/. Output: results/tables/preprocessing_reproducibility.csv"""
import hashlib
import io
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solarintel.acquire import SITES, slug  # noqa: E402
from solarintel.data import build_site  # noqa: E402

frozen = json.load(open(ROOT / "datasets" / "metadata" / "processed_freeze_sha256.json"))["files"]
rows = []
for s in SITES:
    buf = io.StringIO()
    build_site(s).to_csv(buf, index_label="date", lineterminator="\n")
    data = buf.getvalue().encode()
    on_disk = (ROOT / "datasets" / "processed" / f"daily_{slug(s)}.csv").read_bytes()
    rebuilt_sha = hashlib.sha256(data).hexdigest()
    disk_sha = hashlib.sha256(on_disk).hexdigest()
    same = rebuilt_sha == frozen[f"daily_{slug(s)}.csv"]["sha256"] == disk_sha
    if not same:  # newline convention can differ by OS; then compare parsed values exactly
        a = pd.read_csv(io.BytesIO(data)); b = pd.read_csv(io.BytesIO(on_disk))
        try:
            pd.testing.assert_frame_equal(a, b, check_exact=True); same = "values identical (byte layout differs)"
        except AssertionError as e:
            same = f"DIFFERENT: {str(e)[:200]}"
    rows.append({"site": s, "rebuilt_sha256": rebuilt_sha, "frozen_sha256": frozen[f"daily_{slug(s)}.csv"]["sha256"],
                 "disk_sha256": disk_sha, "reproduced": same})
out = pd.DataFrame(rows)
(ROOT / "results" / "tables").mkdir(parents=True, exist_ok=True)
out.to_csv(ROOT / "results" / "tables" / "preprocessing_reproducibility.csv", index=False)
print(out[["site", "reproduced"]].to_string(index=False))
sys.exit(0 if all(r is True or str(r).startswith("values identical") for r in out.reproduced) else 1)
