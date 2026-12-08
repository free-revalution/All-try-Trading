"""Render NAV / position PNG briefs for Slack / local review."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.broker.store import LedgerStore
from app.config import load_app_config, resolve_path


def render_visual_brief(*, out_dir: Path | None = None) -> dict[str, Any]:
    """Build NAV curve + position pie PNGs from the paper ledger.

    Returns paths and a short markdown summary. Requires matplotlib.
    """
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise ImportError(
            "matplotlib required for render-brief. Install: pip install 'matplotlib>=3.7,<3.10'"
        ) from exc

    cfg = load_app_config()
    account_id = str(cfg["paper"].get("account_id", "default"))
    ledger_db = resolve_path(cfg["paths"]["ledger_db"])
    artifacts = resolve_path(cfg["paths"]["artifacts_dir"])

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    brief_dir = out_dir or (artifacts / "briefs" / stamp)
    brief_dir.mkdir(parents=True, exist_ok=True)

    result: dict[str, Any] = {
        "account_id": account_id,
        "brief_dir": str(brief_dir),
        "nav_png": None,
        "positions_png": None,
        "markdown_path": None,
        "markdown": None,
        "points": 0,
        "positions": 0,
    }

    if not ledger_db.exists():
        md = (
            f"# Paper brief {stamp}\n\n"
            f"- account: `{account_id}`\n"
            "- ledger: missing (run daily-run first)\n\n"
            "研究用纸面模拟，不构成投资建议。\n"
        )
        md_path = brief_dir / "brief.md"
        md_path.write_text(md, encoding="utf-8")
        result["markdown"] = md
        result["markdown_path"] = str(md_path)
        return result

    store = LedgerStore(ledger_db)
    try:
        history = store.cash_history(account_id)
        latest = store.latest_cash(account_id)
        positions: list[dict[str, Any]] = []
        if latest:
            positions = store.positions_for_date(account_id, latest["trade_date"])
    finally:
        store.close()

    result["points"] = len(history)
    result["positions"] = len(positions)

    nav_png = brief_dir / "nav.png"
    if history:
        dates = [h["trade_date"] for h in history]
        navs = [float(h["nav"]) for h in history]
        fig, ax = plt.subplots(figsize=(8, 3.5))
        ax.plot(dates, navs, color="#1f4e79", linewidth=1.8)
        ax.set_title(f"NAV — {account_id}")
        ax.set_ylabel("NAV")
        ax.tick_params(axis="x", labelrotation=45, labelsize=7)
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(nav_png, dpi=120)
        plt.close(fig)
        result["nav_png"] = str(nav_png)
    else:
        fig, ax = plt.subplots(figsize=(6, 2.5))
        ax.text(0.5, 0.5, "No NAV history", ha="center", va="center")
        ax.axis("off")
        fig.savefig(nav_png, dpi=120)
        plt.close(fig)
        result["nav_png"] = str(nav_png)

    pos_png = brief_dir / "positions.png"
    fig, ax = plt.subplots(figsize=(6, 6))
    if positions:
        labels = []
        sizes = []
        for p in positions:
            qty = int(p["qty_total"])
            px = p.get("mtm_price")
            if px is None:
                px = p.get("avg_cost") or 0
            mv = qty * float(px)
            if mv <= 0:
                continue
            labels.append(str(p["instrument"]))
            sizes.append(mv)
        if sizes:
            ax.pie(sizes, labels=labels, autopct="%1.1f%%", startangle=90)
            ax.set_title("Positions (mark-to-market)")
        else:
            ax.text(0.5, 0.5, "No position market value", ha="center", va="center")
            ax.axis("off")
    else:
        ax.text(0.5, 0.5, "Flat (no positions)", ha="center", va="center")
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(pos_png, dpi=120)
    plt.close(fig)
    result["positions_png"] = str(pos_png)

    cash = float(latest["cash_available"]) if latest else None
    nav = float(latest["nav"]) if latest else None
    td = latest["trade_date"] if latest else None
    lines = [
        f"# Paper brief {stamp}",
        "",
        f"- account: `{account_id}`",
        f"- as_of: `{td}`",
        f"- cash: {cash}",
        f"- nav: {nav}",
        f"- history_points: {len(history)}",
        f"- open_positions: {len(positions)}",
        "",
        "## Charts",
        f"- NAV: `{nav_png.name}`",
        f"- Positions: `{pos_png.name}`",
        "",
        "## Positions",
        "| instrument | qty | sellable | avg_cost | mtm |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    if positions:
        for p in positions[:30]:
            lines.append(
                f"| {p['instrument']} | {p['qty_total']} | {p['qty_sellable']} | "
                f"{float(p['avg_cost']):.4f} | {p.get('mtm_price')} |"
            )
    else:
        lines.append("| — | — | — | — | — |")
    lines += [
        "",
        "研究用纸面模拟，不构成投资建议，不代表实盘可成交。",
        "",
    ]
    md = "\n".join(lines)
    md_path = brief_dir / "brief.md"
    md_path.write_text(md, encoding="utf-8")
    result["markdown"] = md
    result["markdown_path"] = str(md_path)
    return result
