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

```bash
cd /home/box/projects/All-try-Trading
export LIVE_TRADING=false
source .venv/bin/activate
export PYTHONPATH=src
# Important: clear proxies; Clash/TUN 198.18.x.x breaks Baostock
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
export NO_PROXY=baostock.com,.baostock.com,www.baostock.com
export BAOSTOCK_SOCKET_TIMEOUT=30
# Optional smoke: export BAOSTOCK_MAX_INSTRUMENTS=30
python -m app.main open-book --yes
python -m app.main snapshot
```

`open-book` **先 sync 成功再删账本**。若 Baostock 卡住（CPU 100%、连到 `198.18.0.1`）：杀进程、**不要**假定账本已更新；可从 git 恢复 `data/ledger/paper.sqlite3`，修网络后再开书。

## Routine 建议文案

- 时间：交易日 18:30（Asia/Shanghai）
- 指令：在仓库根目录执行 `python -m app.main paper-day`；成功后 `snapshot` 摘要发到对话；失败只告警、不重置。

## 禁止

- 未经确认的 `open-book` / `reset-ledger` / `set-init-cash` / `daily-run`
- `LIVE_TRADING=true`
- 把 `.env` 密钥贴进回复
