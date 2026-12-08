"""Load YAML configs with environment-variable overrides."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_APP_CONFIG = REPO_ROOT / "configs" / "app.yaml"


def _deep_get(data: dict[str, Any], dotted: str, default: Any = None) -> Any:
    cur: Any = data
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def _set_nested(data: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    cur = data
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value


def _coerce_env(raw: str, sample: Any) -> Any:
    if isinstance(sample, bool):
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(sample, int) and not isinstance(sample, bool):
        return int(raw)
    if isinstance(sample, float):
        return float(raw)
    return raw


# env var -> dotted config path
_ENV_MAP: dict[str, str] = {
    "APP_TZ": "app.timezone",
    "INIT_CASH": "paper.init_cash",
    "QLIB_PROVIDER_URI": "paths.qlib_provider_uri",
    "LEDGER_DB": "paths.ledger_db",
    "ARTIFACTS_DIR": "paths.artifacts_dir",
    "LIVE_TRADING": "app.live_trading",
    "DATA_SOURCE_PRIMARY": "data_source.primary",
}


def load_yaml(path: Path | str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"YAML root must be a mapping: {path}")
    return data


def apply_env_overrides(cfg: dict[str, Any]) -> dict[str, Any]:
    for env_key, dotted in _ENV_MAP.items():
        raw = os.environ.get(env_key)
        if raw is None or raw == "":
            continue
        sample = _deep_get(cfg, dotted)
        _set_nested(cfg, dotted, _coerce_env(raw, sample if sample is not None else raw))
    return cfg


def validate_config(cfg: dict[str, Any]) -> None:
    init_cash = float(_deep_get(cfg, "paper.init_cash", 0) or 0)
    if init_cash <= 0:
        raise ValueError("paper.init_cash must be > 0")

    live = _deep_get(cfg, "app.live_trading", False)
    if live is True or str(live).lower() == "true":
        raise RuntimeError(
            "LIVE_TRADING / app.live_trading must remain false. "
            "This project is paper-trading only; broker adapters are forbidden."
        )

    # Region is always CN for this project
    region = os.environ.get("QLIB_REGION", "cn")
    if region.lower() not in {"cn", "reg_cn"}:
        raise ValueError("region must be cn (A-share only)")


def resolve_path(path_str: str, root: Path | None = None) -> Path:
    """Resolve relative paths against repo root; leave absolute paths as-is."""
    p = Path(path_str).expanduser()
    if p.is_absolute():
        return p
    base = root or REPO_ROOT
    return (base / p).resolve()


def load_app_config(path: Path | str | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else DEFAULT_APP_CONFIG
    if not cfg_path.is_absolute():
        cfg_path = REPO_ROOT / cfg_path
    cfg = load_yaml(cfg_path)
    apply_env_overrides(cfg)
    validate_config(cfg)
    return cfg


def load_fees(path: Path | str | None = None) -> dict[str, Any]:
    p = Path(path) if path else REPO_ROOT / "configs" / "fees.yaml"
    return load_yaml(p if p.is_absolute() else REPO_ROOT / p)


def load_boards(path: Path | str | None = None) -> dict[str, Any]:
    p = Path(path) if path else REPO_ROOT / "configs" / "boards.yaml"
    return load_yaml(p if p.is_absolute() else REPO_ROOT / p)


def load_etf_rules(path: Path | str | None = None) -> dict[str, Any]:
    p = Path(path) if path else REPO_ROOT / "configs" / "etf_rules.yaml"
    return load_yaml(p if p.is_absolute() else REPO_ROOT / p)
