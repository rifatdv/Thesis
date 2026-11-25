"""Notebook helpers (stdlib + pandas only, so they import in the default Colab kernel as well as locally).

The research computations run as the verified experiment scripts in a pinned environment (Colab: /content/si-venv
built by colab/setup_env.sh; local: F:\\Solar-Intelligence\\.venv). Notebooks call them through run_step(), which
streams output to logs/<name>.log (on Google Drive when in Colab) so progress survives a disconnect; every script
is resumable (checkpoints with provenance, DECISION_LOG D-6B-004)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

IN_COLAB = "google.colab" in sys.modules
DRIVE_ROOT = Path("/content/drive/MyDrive/Solar-Intelligence")


def setup(need_gpu: bool = False) -> dict:
    """Locate the project, build/verify the pinned environment, return a context dict."""
    if IN_COLAB:
        from google.colab import drive  # type: ignore
        if not Path("/content/drive/MyDrive").exists():
            drive.mount("/content/drive")
        root, py = DRIVE_ROOT, "/content/si-venv/bin/python"
        subprocess.run(["bash", str(root / "colab" / "setup_env.sh")], check=True)
    else:
        here = Path.cwd()
        root = here.parent if here.name == "notebooks" else here
        py = sys.executable
    os.chdir(root)
    sys.path.insert(0, str(root / "src"))
    gpu = subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).returncode == 0
    if need_gpu and not gpu:
        print("WARNING: this notebook's GPU steps need a CUDA GPU (Colab: Runtime > Change runtime type > T4 GPU). "
              "GPU steps will be skipped; CPU steps and result inspection still run.")
    ctx = {"root": root, "py": py, "colab": IN_COLAB, "gpu": gpu}
    print({k: str(v) for k, v in ctx.items()})
    return ctx


def run_step(ctx: dict, args: list[str], log: str, env: dict | None = None, tail: int = 40) -> int:
    """Run `python <args>` in the pinned environment; output appended to logs/<log>.log; raises on failure."""
    logs = Path(ctx["root"]) / "logs"; logs.mkdir(exist_ok=True)
    e = {**os.environ, "MPLBACKEND": "Agg", "PYTHONUNBUFFERED": "1", **(env or {})}
    path = logs / f"{log}.log"
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n=== {datetime.now(timezone.utc).isoformat(timespec='seconds')} {' '.join(args)} env={env or {}}\n"); f.flush()
        r = subprocess.run([ctx["py"], "-W", "ignore", *args], cwd=ctx["root"], stdout=f, stderr=subprocess.STDOUT, env=e)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    print("\n".join(lines[-tail:]))
    if r.returncode:
        raise RuntimeError(f"step {' '.join(args)} failed (exit {r.returncode}); see logs/{log}.log")
    return r.returncode


def verify_frozen(ctx: dict) -> "pd.DataFrame":  # noqa: F821
    """SHA-256 of the processed datasets against the frozen manifest; raises if any differs."""
    import pandas as pd
    root = Path(ctx["root"])
    man = json.load(open(root / "datasets" / "metadata" / "processed_freeze_sha256.json"))
    rows = []
    for name, v in man["files"].items():
        h = hashlib.sha256((root / "datasets" / "processed" / name).read_bytes()).hexdigest()
        rows.append({"file": name, "sha256": h[:16] + "...", "matches_frozen": h == v["sha256"]})
    df = pd.DataFrame(rows)
    if not df.matches_frozen.all():
        raise RuntimeError("processed data differ from the frozen manifest (D-6B-004)")
    return df


def save_fig(fig, ctx: dict, name: str) -> None:
    """High-resolution PNG + vector SVG in results/figures."""
    out = Path(ctx["root"]) / "results" / "figures"; out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"{name}.png", dpi=300, bbox_inches="tight"); fig.savefig(out / f"{name}.svg", bbox_inches="tight")
