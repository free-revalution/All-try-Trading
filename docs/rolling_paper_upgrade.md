# 滚动纸面：从 MVP 动量到 LightGBM 回测（Phase B）

当前默认日环：

1. Baostock 拉沪深300日线 → `data/market/baostock/`
2. MVP 动量分数 → `data/models/pred_latest.parquet`
3. `TopkDropout` + PaperBroker → 账本 / 日报

这已满足「虚拟钱 + 收盘后真行情自动调仓」。下面是升级到原 Phase 1 LightGBM 信号与完整历史回测的路径（不挡 MVP）。

## 1. 历史重放（仍用 Baostock）

```bash
python -m app.main sync-quotes --days 400
# 选定一段交易日，逐日（或写循环）：
python -m app.main paper-day --date YYYY-MM-DD --skip-sync --lookback 20
```

用于检查规则与资金曲线；信号仍是 MVP 动量。

## 2. 灌入 / 更新 Qlib provider

1. 继续可用社区包：`./scripts/bootstrap_cn_data.sh`
2. 或把 Baostock 缓存转换成 Qlib bin（扩展 `src/app/data_ingest/qlib_converter.py`）
3. 确认 `python -m app.main smoke-qlib` 日历覆盖到最近交易日

## 3. 拉长 LightGBM 工作流窗口

编辑 `configs/qlib/workflow_lightgbm_alpha158.yaml`：

- `data_handler_config.end_time` / `segments.test` 延伸到最近月份
- 重新 `python -m app.main backtest` 与 `export-pred`
- 日环改为优先读 mlruns 导出的 `pred_latest.parquet`（可把 `score-mvp` 变为仅 fallback）

## 4. 与 RD-Agent

RD-Agent / MiniMax 仍只用于因子研发旁路，**不替代** `paper-day`。合并思路见 `configs/rdagent/merge_guide.md`。

## 5. 验收（升级后）

- `daily-run` / `paper-day` 的 `quote_source` 可为 `qlib` 或 `baostock`
- snapshot 的 `trade_date` 为最近交易日
- Phase 1 `artifacts/phase1/qlib_ana.json` 与可选 alphalens 报告可复现
