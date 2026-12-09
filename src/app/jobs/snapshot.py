"""Paper account snapshot / ledger reset for CLI and Slack bot bridge."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.broker.store import LedgerStore
from app.config import REPO_ROOT, load_app_config, resolve_path


def _latest_report_path(artifacts: Path) -> str | None:
    latest = artifacts / "latest" / "daily_report.md"
    if latest.exists():
        return str(latest)
    days = sorted(
        [p for p in artifacts.glob("*/daily_report.md") if p.parent.name[0].isdigit()],
        reverse=True,
    )
    return str(days[0]) if days else None


def collect_snapshot(*, fill_limit: int = 20) -> dict[str, Any]:
    cfg = load_app_config()
    account_id = str(cfg["paper"].get("account_id", "default"))
    init_cash = float(cfg["paper"]["init_cash"])
    ledger_db = resolve_path(cfg["paths"]["ledger_db"])
    artifacts = resolve_path(cfg["paths"]["artifacts_dir"])

    out: dict[str, Any] = {
        "account_id": account_id,
        "init_cash": init_cash,
        "ledger_db": str(ledger_db),
        "ledger_exists": ledger_db.exists(),
        "live_trading": bool(cfg.get("app", {}).get("live_trading", False)),
        "cash": None,
        "nav": None,
        "trade_date": None,
        "positions": [],
        "recent_fills": [],
        "daily_report_path": _latest_report_path(artifacts),
        "daily_report_excerpt": None,
    }

    if not ledger_db.exists():
        return out

    store = LedgerStore(ledger_db)
    try:
        acct = store.get_account(account_id)
        if acct:
            out["init_cash"] = float(acct.get("init_cash") or init_cash)
        latest = store.latest_cash(account_id)
        if latest:
            out["trade_date"] = latest["trade_date"]
            out["cash"] = float(latest["cash_available"])
            out["nav"] = float(latest["nav"])
            out["positions"] = store.positions_for_date(account_id, latest["trade_date"])
            out["recent_fills"] = store.recent_fills(
                limit=fill_limit, trade_date=latest["trade_date"]
            )
        else:
            out["recent_fills"] = store.recent_fills(limit=fill_limit)
    finally:
        store.close()

    report = out["daily_report_path"]
    if report:
        try:
            text = Path(report).read_text(encoding="utf-8")
            out["daily_report_excerpt"] = text[:4000]
        except OSError:
            pass
    return out


def print_snapshot(*, fill_limit: int = 20) -> int:
    print(json.dumps(collect_snapshot(fill_limit=fill_limit), ensure_ascii=False, indent=2))
    return 0


def reset_ledger(*, yes: bool, account_only: bool = False) -> dict[str, Any]:
    """Delete ledger DB file, or clear one account inside it.

    Requires yes=True (CLI --yes) to proceed.
    """
    if not yes:
        raise ValueError("refusing to reset without --yes")

    cfg = load_app_config()
    if bool(cfg.get("app", {}).get("live_trading", False)):
        raise RuntimeError("live_trading must be false; refuse reset")

    account_id = str(cfg["paper"].get("account_id", "default"))
    ledger_db = resolve_path(cfg["paths"]["ledger_db"])

    if account_only and ledger_db.exists():
        store = LedgerStore(ledger_db)
        try:
            store.clear_account(account_id)
        finally:
            store.close()
        return {
            "mode": "account_clear",
            "account_id": account_id,
            "ledger_db": str(ledger_db),
            "deleted_file": False,
        }

    removed = False
    if ledger_db.exists():
        ledger_db.unlink()
        removed = True
    # also drop wal/shm if present
    for suffix in ("-wal", "-shm"):
        side = Path(str(ledger_db) + suffix)
        if side.exists():
            side.unlink()
    return {
        "mode": "file_delete",
        "account_id": account_id,
        "ledger_db": str(ledger_db),
        "deleted_file": removed,
        "init_cash_next": float(cfg["paper"]["init_cash"]),
        "note": "Next daily-run will create a fresh account with current init_cash",
    }


def set_init_cash(amount: float, *, also_env: bool = True) -> dict[str, Any]:
    """Update INIT_CASH in .env (preferred for overrides). Does not reset ledger."""
    if amount <= 0:
        raise ValueError("init_cash must be > 0")

    env_path = REPO_ROOT / ".env"
    wrote_env = False
    if also_env:
        lines: list[str] = []
        if env_path.exists():
            lines = env_path.read_text(encoding="utf-8").splitlines()
        found = False
        new_lines: list[str] = []
        for line in lines:
            if line.startswith("INIT_CASH="):
                new_lines.append(f"INIT_CASH={amount:g}")
                found = True
            else:
                new_lines.append(line)
        if not found:
            new_lines.append(f"INIT_CASH={amount:g}")
        env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        wrote_env = True

    return {
        "init_cash": amount,
        "wrote_env": wrote_env,
        "env_path": str(env_path) if wrote_env else None,
        "needs_reset": True,
        "note": "Call reset-ledger --yes so the next daily-run opens with the new init_cash",
    }
