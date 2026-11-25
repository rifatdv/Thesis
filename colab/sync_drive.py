"""Checksum-verified sync between F:\\Solar-Intelligence and Google Drive (Drive for Desktop) - DECISION_LOG D-002.

  python colab/sync_drive.py push   # local-owned files  -> Drive  (code, processed data, local results)
  python colab/sync_drive.py pull   # Colab-owned files  -> local  (GPU forecasting parts, LLM runs, Colab logs)
  python colab/sync_drive.py verify-manifest <manifest.json> <root>   # re-hash files against a manifest

Every path pattern has exactly one owner, so neither side can overwrite the other's outputs. A file is copied only
if its SHA-256 differs; after copying, the destination is re-hashed and must match. Each run writes a manifest
(logs/transfer_manifest_<dir>_<utc>.json) on both sides; Colab re-verifies pushes with verify-manifest against the
cloud copy. Credentials, .env, .git, .venv, HF caches and model weights are never synced."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import shutil
import string
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

LOCAL = Path(__file__).resolve().parents[1]

PUSH = [  # owned by the local machine
    "src/**/*.py", "experiments/*.py", "colab/*", "tests/*.py", "notebooks/*.ipynb", "research/PROTOCOL.md", "docs/DECISION_LOG.md",
    "datasets/DATASET_REGISTRY.md", "datasets/processed/*", "datasets/metadata/*", "datasets/raw/documents/*",
    "datasets/raw/nwp_previous_runs/*", "models/system_design.json", "models/forecast_selection.json",
    "results/forecast/run_*_cpu.pkl", "results/forecast/checkpoints/*_cpu*", "results/scheduling/*",
    "results/tables/*", "results/figures/*", "research/literature/sources/*.json",
    "results/Solar_Intelligence_Results.xlsx", "results/provenance.json", "results/forecast/test_*.pkl",
    "results/forecast/scheduler_forecasts_operational.pkl", "results/forecast/run_*_cpu.pkl", "models/scheduler_config.json",
    "datasets/excel/*", "thesis/build/Solar_Intelligence_Thesis.docx", "thesis/build/Solar_Intelligence_Thesis.pdf",
    "thesis/chapters/*", "thesis/tables/*", "thesis/facts.json", "thesis/review/*", "thesis/build/original_v1/*",
    "thesis/build/Solar_Intelligence_Thesis_Revised.docx", "thesis/build/Solar_Intelligence_Thesis_Revised.pdf",
]
PULL = [  # owned by Colab
    "results/forecast/run_*_gpu.pkl", "results/forecast/checkpoints/*_gpu*", "results/llm/*", "logs/*",
]
NEVER = ["*.env", ".env*", "*cred*", "*secret*", "*.key", "*.pem", ".cdsapirc", ".git/*", ".venv/*",
         "models/hf_cache/*", "models/llm/*", "*/__pycache__/*", "*.pyc", "*.tmp"]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def find_drive_root() -> Path:
    for d in string.ascii_uppercase:
        for sub in ("My Drive", "Meine Ablage", ""):
            p = Path(f"{d}:/") / sub / "Solar-Intelligence"
            if sub and p.is_dir():
                return p
    raise SystemExit("Drive for Desktop folder 'My Drive/Solar-Intelligence' not found on any drive letter")


def match(rel: str, pats) -> bool:
    return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel, p.replace("**/", "")) for p in pats)


def files(root: Path, pats):
    for p in root.rglob("*"):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            if match(rel, pats) and not match(rel, NEVER):
                yield rel, p


def sync(src: Path, dst: Path, pats, direction: str) -> dict:
    rows, n_copy = [], 0
    for rel, p in sorted(files(src, pats)):
        h = sha(p)
        q = dst / rel
        if q.exists() and sha(q) == h:
            rows.append({"path": rel, "sha256": h, "bytes": p.stat().st_size, "action": "unchanged"}); continue
        q.parent.mkdir(parents=True, exist_ok=True)
        tmp = q.with_name(q.name + ".partial")
        shutil.copy2(p, tmp)
        if sha(tmp) != h:
            tmp.unlink(); raise SystemExit(f"checksum mismatch after copy: {rel}")
        tmp.replace(q)
        if sha(q) != h:
            raise SystemExit(f"checksum mismatch after rename: {rel}")
        rows.append({"path": rel, "sha256": h, "bytes": p.stat().st_size, "action": "copied"}); n_copy += 1
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    man = {"direction": direction, "utc": ts, "source": str(src), "destination": str(dst), "files": rows}
    for root in (src, dst):
        (root / "logs").mkdir(exist_ok=True)
        (root / "logs" / f"transfer_manifest_{direction}_{ts}.json").write_text(json.dumps(man, indent=1))
    print(f"{direction}: {n_copy} copied, {len(rows) - n_copy} unchanged, all SHA-256 verified -> "
          f"logs/transfer_manifest_{direction}_{ts}.json")
    return man


def verify_manifest(manifest: Path, root: Path) -> None:
    man = json.loads(manifest.read_text())
    bad = [r["path"] for r in man["files"] if not (root / r["path"]).exists() or sha(root / r["path"]) != r["sha256"]]
    print(f"{len(man['files']) - len(bad)}/{len(man['files'])} files match", "| MISMATCH:" if bad else "", bad[:20])
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "verify-manifest":
        verify_manifest(Path(sys.argv[2]), Path(sys.argv[3])); sys.exit()
    drive = Path(sys.argv[2]) if len(sys.argv) > 2 else find_drive_root()
    t = time.time()
    if cmd == "push":
        sync(LOCAL, drive, PUSH, "push")
    elif cmd == "pull":
        sync(drive, LOCAL, PULL, "pull")
    print(round(time.time() - t, 1), "s")
