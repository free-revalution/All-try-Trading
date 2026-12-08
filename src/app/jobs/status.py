"""Project readiness / phase status summary."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from app.config import REPO_ROOT, load_app_config, resolve_path
from app.research.predict import find_latest_pred_pkl

_RDAGENT_IMAGE = "a-share-paper-trading-rdagent:local"


def collect_status() -> dict:
    cfg = load_app_config()
    paths = cfg["paths"]
    provider = resolve_path(paths["qlib_provider_uri"])
    models = resolve_path(paths["models_dir"])
    ledger = resolve_path(paths["ledger_db"])
    artifacts = resolve_path(paths["artifacts_dir"])
    meta = resolve_path(paths["meta_dir"])

    pred_pkl = find_latest_pred_pkl(REPO_ROOT / "mlruns")
    pred_parquet = models / "pred_latest.parquet"
    latest_report = None
    if (artifacts / "latest" / "daily_report.md").exists():
        latest_report = str(artifacts / "latest" / "daily_report.md")
    else:
        days = sorted(
            [p for p in artifacts.glob("*/daily_report.md") if p.parent.name[0].isdigit()],
            reverse=True,
        )
        if days:
            latest_report = str(days[0])

    docker = _docker_status()

    return {
        "phase1_qlib_data": (provider / "calendars").is_dir(),
        "phase1_mlruns_pred": str(pred_pkl) if pred_pkl else None,
        "phase2_pred_parquet": pred_parquet.exists(),
        "phase2_pred_parquet_path": str(pred_parquet) if pred_parquet.exists() else None,
        "phase2_ledger": ledger.exists(),
        "phase2_latest_report": latest_report,
        "meta_instruments": (meta / "instruments.parquet").exists(),
        "live_trading": bool(cfg.get("app", {}).get("live_trading", False)),
        "init_cash": cfg.get("paper", {}).get("init_cash"),
        "minimax_env_file": (REPO_ROOT / ".env").exists(),
        "rdagent_env": (REPO_ROOT / "docker" / "rdagent.env").exists(),
        "factor_probe": (REPO_ROOT / "data" / "rdagent" / "out" / "factor_probe_latest.json").exists(),
        "phase4_alphalens_report": (
            (artifacts / "phase4" / "alphalens_report.md").exists()
            or (REPO_ROOT / "reports" / "phase4" / "alphalens_report.md").exists()
        ),
        "alphalens_installed": _alphalens_installed(),
        "docker_engine": docker["engine"],
        "rdagent_image": docker["rdagent_image"],
        "rdagent_image_hint": (
            "ok"
            if docker["rdagent_image"]
            else "scripts/build_rdagent_image.sh (needs Docker engine Running; Clash 系统代理 OFF)"
        ),
    }


def _alphalens_installed() -> bool:
    from app.optional_path import ensure_optional_deps

    ensure_optional_deps()
    try:
        import alphalens  # noqa: F401

        return True
    except ImportError:
        return False


def _docker_status() -> dict:
    """Best-effort Docker engine + RD-Agent image probe (never raises)."""
    out = {"engine": False, "rdagent_image": False}
    if not shutil.which("docker"):
        return out
    env = os.environ.copy()
    orb_sock = Path.home() / ".orbstack" / "run" / "docker.sock"
    if orb_sock.is_socket() and "DOCKER_HOST" not in env:
        env["DOCKER_HOST"] = f"unix://{orb_sock}"
    try:
        probe = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=8,
            env=env,
            check=False,
        )
        out["engine"] = probe.returncode == 0
        if not out["engine"]:
            return out
        imgs = subprocess.run(
            ["docker", "images", "-q", _RDAGENT_IMAGE],
            capture_output=True,
            text=True,
            timeout=8,
            env=env,
            check=False,
        )
        out["rdagent_image"] = bool(imgs.stdout.strip()) and imgs.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return out
    return out


def print_status() -> int:
    st = collect_status()
    print(json.dumps(st, ensure_ascii=False, indent=2))
    return 0
