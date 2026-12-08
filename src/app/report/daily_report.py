"""Markdown / JSON daily report."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.broker.models import StepResult


def render_daily_markdown(
    *,
    trade_date: str,
    account_id: str,
    init_cash: float,
    result: StepResult,
    benchmark: str = "SH000300",
    bench_ret: float | None = None,
    prev_nav: float | None = None,
) -> str:
    day_ret = None
    if prev_nav and prev_nav > 0:
        day_ret = result.nav / prev_nav - 1.0
    lines = [
        f"# 纸面交易日报 {trade_date}",
        "",
        f"- 账户: {account_id}",
        f"- 初始资金: {init_cash}",
        f"- 期末净值: {result.nav:.4f}",
        f"- 现金: {result.cash:.4f}",
        f"- 日收益: {'' if day_ret is None else f'{day_ret:.4%}'}",
        f"- 基准 {benchmark} 日收益: {'' if bench_ret is None else f'{bench_ret:.4%}'}",
        "",
        "## 成交",
        "| 代码 | 方向 | 数量 | 价格 | 费用合计 |",
        "| --- | --- | --- | --- | --- |",
    ]
    if result.fills:
        for f in result.fills:
            lines.append(
                f"| {f.instrument} | {f.side} | {f.qty} | {f.price:.4f} | {f.fee_total:.4f} |"
            )
    else:
        lines.append("| — | — | — | — | — |")

    lines += [
        "",
        "## 拒单",
        "| 代码 | 方向 | 原因码 | 说明 |",
        "| --- | --- | --- | --- |",
    ]
    if result.rejects:
        for r in result.rejects:
            lines.append(
                f"| {r.get('instrument')} | {r.get('side')} | {r.get('reject_code')} | {r.get('reason')} |"
            )
    else:
        lines.append("| — | — | — | — |")

    lines += [
        "",
        "## 持仓 Top",
        "| 代码 | 数量 | 可卖 | 成本 | 收盘价 |",
        "| --- | --- | --- | --- | --- |",
    ]
    pos_items = sorted(result.positions.items(), key=lambda kv: kv[1].qty_total, reverse=True)[:20]
    if pos_items:
        for inst, p in pos_items:
            lines.append(f"| {inst} | {p.qty_total} | {p.qty_sellable} | {p.avg_cost:.4f} | — |")
    else:
        lines.append("| — | — | — | — | — |")

    lines += [
        "",
        "## 声明",
        "本报告来自研究用纸面模拟，不构成投资建议，不代表实盘可成交。",
        "",
    ]
    return "\n".join(lines)


def write_daily_report(
    artifacts_dir: Path,
    trade_date: str,
    markdown: str,
    payload: dict[str, Any] | None = None,
) -> Path:
    day_dir = artifacts_dir / trade_date
    day_dir.mkdir(parents=True, exist_ok=True)
    md_path = day_dir / "daily_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    latest = artifacts_dir / "latest"
    if latest.is_symlink() or latest.exists():
        if latest.is_symlink() or latest.is_file():
            latest.unlink()
        else:
            # directory leftover
            import shutil

            shutil.rmtree(latest)
    try:
        latest.symlink_to(day_dir.resolve())
    except OSError:
        # Windows or restricted FS: copy marker file
        (artifacts_dir / "latest_date.txt").write_text(trade_date, encoding="utf-8")
    if payload is not None:
        import json

        (day_dir / "nav.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
    return md_path
