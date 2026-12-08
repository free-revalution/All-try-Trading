#!/usr/bin/env python3
"""Controlled Phase-3 MiniMax short loop (does NOT replace daily-run / RD-Agent).

Asks MiniMax for one conservative A-share factor idea and writes artifacts under
data/rdagent/out/. Keeps token use tiny (one chat call, low reasoning).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.llm.minimax_client import chat, load_dotenv, resolve_base_url  # noqa: E402


PROMPT = """你是 A 股量化研究助手。请只输出 JSON（不要 markdown），字段：
name: 英文蛇形因子名
formula: 用 Qlib/Alpha158 风格字段简述（如 $close/$open-1）
horizon: 持有天数整数
rationale: 一句中文理由（<=40字）
risk: 一句风险提示（<=40字）
只给一个偏保守的日频截面因子，禁止实盘下单建议。"""


def main() -> int:
    load_dotenv()
    out_dir = ROOT / "data" / "rdagent" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    resp = chat(
        [
            {"role": "system", "content": "只输出合法 JSON 对象。"},
            {"role": "user", "content": PROMPT},
        ],
        reasoning_effort="low",
    )
    text = (resp.choices[0].message.content or "").strip()
    # strip fences if any
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].strip()

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = {"raw": text, "parse_error": True}

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"factor_probe_{stamp}.json"
    record = {
        "created_at": stamp,
        "provider": "minimax",
        "base_url": resolve_base_url(),
        "model": getattr(resp, "model", None),
        "factor": payload,
        "note": "Probe only; merge into configs/qlib only after human review. RD-Agent fin_factor still optional.",
    }
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    latest = out_dir / "factor_probe_latest.json"
    latest.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"wrote {path}")
    print(json.dumps(payload, ensure_ascii=False, indent=2)[:500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
