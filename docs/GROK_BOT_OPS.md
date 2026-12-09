# Grok Bot 云电脑操作卡（滚动纸面日环）

研究用纸面模拟。`LIVE_TRADING` 必须始终为 `false`。不要把 API Key 发进聊天。

仓库路径（云电脑示例）：`/home/box/projects/All-try-Trading`

## 只读（默认）

用户说「看持仓 / 资金 / 净值」时：

```bash
cd /home/box/projects/All-try-Trading
export LIVE_TRADING=false
source .venv/bin/activate   # 若存在
export PYTHONPATH=src
python -m app.main snapshot
```

用命令输出原样汇报：`trade_date`、`cash`、`nav`、持仓只数。不要编造数字。

## 确认后：今日日环

仅当用户明确说「确认执行今日日环」或等价确认后：

```bash
cd /home/box/projects/All-try-Trading
export LIVE_TRADING=false
source .venv/bin/activate
export PYTHONPATH=src
python -m app.main paper-day
python -m app.main snapshot
```

- 失败则贴 stderr，**不要** `reset-ledger`。
- Baostock 日 K 约 17:30 入库；Routine 建议 **18:30** 之后。
- 非交易日或尚未入库时允许失败告警，次日再跑。

## 确认后：开新模拟盘（销毁旧账本）

旧账本若停在 2020 研究日，与今日宇宙不连续，必须重置。仅当用户明确说「确认重置并开新书」：

Grok Bot 云电脑出站隧道常把 `baostock.com` 解析到 `198.18.x.x`，且 **TCP 10030** 往往不可达。默认做法：在本机 `sync-quotes` 后把 `data/market/baostock/bars.parquet` 推进 git，云端用缓存开书：

```bash
cd /home/box/projects/All-try-Trading
export LIVE_TRADING=false
source .venv/bin/activate
export PYTHONPATH=src
# Prefer seeded cache (no live Baostock TCP):
python -m app.main open-book --yes --skip-sync
python -m app.main snapshot
```

若本机网络可达 Baostock，也可不带 `--skip-sync`（会先 sync 再删账本）。  
`paper-day` 在云电脑上同样建议：`python -m app.main paper-day --skip-sync`（先由本机更新并推送 bars）。

## Routine 建议文案

- 时间：交易日 18:30（Asia/Shanghai）
- 指令：在仓库根目录执行 `python -m app.main paper-day`；成功后 `snapshot` 摘要发到对话；失败只告警、不重置。

## 禁止

- 未经确认的 `open-book` / `reset-ledger` / `set-init-cash` / `daily-run`
- `LIVE_TRADING=true`
- 把 `.env` 密钥贴进回复
