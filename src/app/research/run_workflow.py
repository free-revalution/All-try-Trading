"""Run Qlib qrun workflow from a YAML config."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from app.config import REPO_ROOT, load_app_config, resolve_path


def run_qrun(workflow_config: str | Path | None = None, cwd: Path | None = None) -> int:
    """Execute `qrun <yaml>` equivalent to the official CLI.

    Do not import from a checkout of the Qlib repo root in a way that
    shadows the installed package (official warning).
    """
    cfg = load_app_config()
    wf = workflow_config or cfg["research"]["workflow_config"]
    wf_path = Path(wf)
    if not wf_path.is_absolute():
        wf_path = REPO_ROOT / wf_path
    if not wf_path.exists():
        raise FileNotFoundError(f"workflow config not found: {wf_path}")

    workdir = cwd or REPO_ROOT
    env = os.environ.copy()
    # Ensure installed package is preferred over any local qlib checkout
    src = str(REPO_ROOT / "src")
    env["PYTHONPATH"] = src + os.pathsep + env.get("PYTHONPATH", "")

    provider = resolve_path(cfg["paths"]["qlib_provider_uri"])
    print(f"Running qrun {wf_path} (provider={provider})")
    proc = subprocess.run(
        [sys.executable, "-m", "qlib.cli.run", str(wf_path)],
        cwd=str(workdir),
        env=env,
        check=False,
    )
    return proc.returncode


def main() -> None:
    code = run_qrun()
    raise SystemExit(code)


if __name__ == "__main__":
    main()
