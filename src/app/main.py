"""CLI entry for paper trading sandbox."""

from __future__ import annotations

import argparse

from app.optional_path import ensure_optional_deps

ensure_optional_deps()


def cmd_smoke_qlib(_: argparse.Namespace) -> int:
    from app.config import load_app_config, resolve_path
    from app.research.qlib_init import smoke_print

    cfg = load_app_config()
    provider = resolve_path(cfg["paths"]["qlib_provider_uri"])
    smoke_print(provider)
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    from app.config import REPO_ROOT, load_app_config, resolve_path
    from app.research.analyze import dump_ana_json, summarize_recorder_dir
    from app.research.predict import export_pred_from_mlruns
    from app.research.run_workflow import run_qrun

    cfg = load_app_config()
    wf = args.workflow or cfg["research"]["workflow_config"]
    code = run_qrun(wf)
    if code != 0:
        return code
    artifacts = resolve_path(cfg["paths"]["artifacts_dir"])
    summary = summarize_recorder_dir(REPO_ROOT / "mlruns")
    dump_ana_json(summary, artifacts / "phase1" / "qlib_ana.json")
    print(f"wrote {artifacts / 'phase1' / 'qlib_ana.json'}")
    # bridge to daily-run
    try:
        export_pred_from_mlruns(
            REPO_ROOT / "mlruns",
            resolve_path(cfg["paths"]["models_dir"]) / "pred_latest.parquet",
        )
    except Exception as exc:
        print(f"export-pred after backtest skipped: {exc}")
    return 0


def cmd_daily_run(args: argparse.Namespace) -> int:
    from app.jobs.daily_run import run_daily

    path = run_daily(trade_date=args.date, smoke=args.smoke)
    print(path)
    return 0


def cmd_broker_replay(args: argparse.Namespace) -> int:
    from app.jobs.daily_run import run_daily

    path = run_daily(trade_date=args.date, smoke=True)
    print(f"broker-replay -> {path}")
    return 0


def cmd_export_pred(args: argparse.Namespace) -> int:
    from app.config import REPO_ROOT, load_app_config, resolve_path
    from app.research.predict import export_pred_from_mlruns

    cfg = load_app_config()
    out = resolve_path(cfg["paths"]["models_dir"]) / "pred_latest.parquet"
    export_pred_from_mlruns(REPO_ROOT / "mlruns", out, trade_date=args.date)
    return 0


def cmd_status(_: argparse.Namespace) -> int:
    from app.jobs.status import print_status

    return print_status()


def cmd_minimax_smoke(_: argparse.Namespace) -> int:
    from app.llm.minimax_client import load_dotenv, smoke_chat

    loaded = load_dotenv()
    if loaded:
        print(f"loaded env from {loaded}")
    text = smoke_chat()
    if not text:
        print("minimax-smoke failed: empty response")
        return 1
    print(f"minimax-smoke ok: {text[:200]}")
    return 0


def cmd_factor_probe(_: argparse.Namespace) -> int:
    import runpy
    from app.config import REPO_ROOT

    runpy.run_path(str(REPO_ROOT / "scripts" / "phase3_minimax_factor_probe.py"), run_name="__main__")
    return 0


def cmd_alphalens_report(args: argparse.Namespace) -> int:
    from app.config import load_app_config, resolve_path
    from app.research.alphalens_report import run_alphalens_report

    from pathlib import Path

    cfg = load_app_config()
    pred = Path(args.pred) if args.pred else (resolve_path(cfg["paths"]["models_dir"]) / "pred_latest.parquet")
    out = Path(args.out) if args.out else (resolve_path(cfg["paths"]["artifacts_dir"]) / "phase4")
    provider = resolve_path(cfg["paths"]["qlib_provider_uri"])
    summary = run_alphalens_report(
        pred_path=pred,
        provider_uri=provider,
        out_dir=out,
        quantiles=args.quantiles,
        periods=tuple(int(x) for x in args.periods.split(",") if x.strip()),
        max_assets=args.max_assets,
    )
    # Mirror under reports/ for convenience when artifacts/ is local-only
    try:
        mirror = Path("reports") / "phase4"
        mirror.mkdir(parents=True, exist_ok=True)
        for key in ("markdown_path", "json_path"):
            src = Path(summary[key])
            if src.exists():
                (mirror / src.name).write_bytes(src.read_bytes())
    except OSError as exc:
        print(f"reports/ mirror skipped: {exc}")
    print(summary.get("markdown_path"))
    print(summary.get("json_path"))
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    from app.jobs.snapshot import print_snapshot

    return print_snapshot(fill_limit=args.fills)


def cmd_reset_ledger(args: argparse.Namespace) -> int:
    import json

    from app.jobs.snapshot import reset_ledger

    try:
        info = reset_ledger(yes=args.yes, account_only=args.account_only)
    except ValueError as exc:
        print(exc)
        return 2
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def cmd_set_init_cash(args: argparse.Namespace) -> int:
    import json

    from app.jobs.snapshot import set_init_cash

    info = set_init_cash(float(args.amount))
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def cmd_render_brief(args: argparse.Namespace) -> int:
    import json
    from pathlib import Path

    from app.report.visual_brief import render_visual_brief

    out = Path(args.out) if args.out else None
    summary = render_visual_brief(out_dir=out)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_sync_quotes(args: argparse.Namespace) -> int:
    import json

    from app.jobs.paper_day import sync_quotes

    info = sync_quotes(days_back=args.days, end_date=args.end)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if info.get("ok") else 1


def cmd_score_mvp(args: argparse.Namespace) -> int:
    import json

    from app.research.mvp_scores import write_mvp_pred

    info = write_mvp_pred(trade_date=args.date, lookback=args.lookback)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if info.get("ok") else 1


def cmd_paper_day(args: argparse.Namespace) -> int:
    import json

    from app.jobs.paper_day import run_paper_day

    info = run_paper_day(
        trade_date=args.date,
        days_back=args.days,
        lookback=args.lookback,
        skip_sync=args.skip_sync,
        smoke=args.smoke,
        render_brief=args.brief,
    )
    print(json.dumps(info, ensure_ascii=False, indent=2, default=str))
    return 0 if info.get("ok") else 1


def cmd_open_book(args: argparse.Namespace) -> int:
    import json

    from app.jobs.paper_day import open_new_book

    try:
        info = open_new_book(
            yes=args.yes,
            trade_date=args.date,
            days_back=args.days,
            lookback=args.lookback,
            skip_sync=args.skip_sync,
        )
    except ValueError as exc:
        print(exc)
        return 2
    print(json.dumps(info, ensure_ascii=False, indent=2, default=str))
    return 0 if info.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aspaper", description="A-share paper trading CLI")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("smoke-qlib", help="qlib.init + print calendar length")
    s.set_defaults(func=cmd_smoke_qlib)

    b = sub.add_parser("backtest", help="run Alpha158 LightGBM qrun workflow (Phase 1)")
    b.add_argument("--workflow", type=str, default=None, help="path to workflow YAML")
    b.set_defaults(func=cmd_backtest)

    d = sub.add_parser("daily-run", help="Phase 2 daily paper loop")
    d.add_argument("--date", type=str, default=None, help="YYYY-MM-DD")
    d.add_argument(
        "--smoke",
        action="store_true",
        help="use fixture quotes + synthetic scores (no retrain)",
    )
    d.set_defaults(func=cmd_daily_run)

    r = sub.add_parser("broker-replay", help="replay paper broker for a date (smoke quotes)")
    r.add_argument("--date", type=str, default=None)
    r.set_defaults(func=cmd_broker_replay)

    e = sub.add_parser("export-pred", help="export newest mlruns pred.pkl → pred_latest.parquet")
    e.add_argument("--date", type=str, default=None, help="optional YYYY-MM-DD filter")
    e.set_defaults(func=cmd_export_pred)

    st = sub.add_parser("status", help="print phase readiness JSON")
    st.set_defaults(func=cmd_status)

    m = sub.add_parser("minimax-smoke", help="Phase 3 MiniMax chat.completions connectivity")
    m.set_defaults(func=cmd_minimax_smoke)

    f = sub.add_parser("factor-probe", help="Phase 3 MiniMax one-shot factor JSON probe")
    f.set_defaults(func=cmd_factor_probe)

    a = sub.add_parser(
        "alphalens-report",
        help="Phase 4 alphalens-reloaded IC/quantile report from pred_latest.parquet",
    )
    a.add_argument("--pred", type=str, default=None, help="pred parquet path")
    a.add_argument("--out", type=str, default=None, help="output dir (default artifacts/phase4)")
    a.add_argument("--quantiles", type=int, default=5)
    a.add_argument("--periods", type=str, default="1,5,10", help="comma-separated forward days")
    a.add_argument("--max-assets", type=int, default=80)
    a.set_defaults(func=cmd_alphalens_report)

    sn = sub.add_parser("snapshot", help="JSON snapshot: cash/nav/positions/fills/report")
    sn.add_argument("--fills", type=int, default=20, help="recent fills limit")
    sn.set_defaults(func=cmd_snapshot)

    rl = sub.add_parser("reset-ledger", help="delete paper ledger (requires --yes)")
    rl.add_argument("--yes", action="store_true", help="confirm destructive reset")
    rl.add_argument(
        "--account-only",
        action="store_true",
        help="clear current account rows instead of deleting the sqlite file",
    )
    rl.set_defaults(func=cmd_reset_ledger)

    sc = sub.add_parser("set-init-cash", help="write INIT_CASH into .env (does not reset ledger)")
    sc.add_argument("amount", type=float, help="new init cash > 0")
    sc.set_defaults(func=cmd_set_init_cash)

    rb = sub.add_parser("render-brief", help="NAV/position PNG + markdown brief under artifacts/briefs")
    rb.add_argument("--out", type=str, default=None, help="output directory")
    rb.set_defaults(func=cmd_render_brief)

    sq = sub.add_parser("sync-quotes", help="pull Baostock CSI300(+ETF) day bars into data/market/baostock")
    sq.add_argument("--days", type=int, default=60, help="calendar days of history to refresh")
    sq.add_argument("--end", type=str, default=None, help="YYYY-MM-DD end date (default today)")
    sq.set_defaults(func=cmd_sync_quotes)

    sm = sub.add_parser("score-mvp", help="write momentum MVP scores → pred_latest.parquet")
    sm.add_argument("--date", type=str, default=None, help="YYYY-MM-DD")
    sm.add_argument("--lookback", type=int, default=20, help="momentum lookback bars")
    sm.set_defaults(func=cmd_score_mvp)

    pd_ = sub.add_parser(
        "paper-day",
        help="Baostock sync → MVP score → daily-run → snapshot (rolling paper session)",
    )
    pd_.add_argument("--date", type=str, default=None, help="YYYY-MM-DD (default: latest in cache)")
    pd_.add_argument("--days", type=int, default=60, help="sync lookback calendar days")
    pd_.add_argument("--lookback", type=int, default=20, help="MVP momentum lookback")
    pd_.add_argument("--skip-sync", action="store_true", help="reuse existing Baostock cache")
    pd_.add_argument("--smoke", action="store_true", help="fixture smoke path (no Baostock)")
    pd_.add_argument("--brief", action="store_true", help="also render visual brief")
    pd_.set_defaults(func=cmd_paper_day)

    ob = sub.add_parser(
        "open-book",
        help="reset ledger then first Baostock paper-day (requires --yes)",
    )
    ob.add_argument("--yes", action="store_true", help="confirm destructive ledger reset")
    ob.add_argument("--date", type=str, default=None, help="YYYY-MM-DD first session")
    ob.add_argument("--days", type=int, default=60)
    ob.add_argument("--lookback", type=int, default=20)
    ob.add_argument(
        "--skip-sync",
        action="store_true",
        help="use existing data/market/baostock cache (for hosts that cannot reach Baostock TCP)",
    )
    ob.set_defaults(func=cmd_open_book)

    return p


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
