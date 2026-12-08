# A-share / ETF Paper Trading Sandbox

研究用 **纸面（paper）** 模拟交易沙盒：Qlib（Alpha158 + `qrun` + SigAna/PortAna）为分析骨干，自研 `PaperBroker`（Phase 2）按 A 股 / 场内 ETF 规则记账，Docker 日频调度（Phase 2）。

**非实盘、非投资建议。** 不替代任何定投或真实交易决策。`LIVE_TRADING` 必须保持 `false`。

## Phase status

| Phase | 内容 | 状态 |
| --- | --- | --- |
| 1 | 合法 CN 数据 + `REG_CN` + Alpha158 LightGBM workflow 回测 | 完成 |
| 2 | `PaperBroker` + Docker 日环 + 日报 | 完成（本地冒烟） |
| 3 | RD-Agent + **仅 MiniMax** LLM | 完成（连通 + 因子探针；镜像 `a-share-paper-trading-rdagent:local`） |
| 4 | 可选 alphalens-reloaded | 完成（IC/分组报告脚本 + CLI） |

**v1 禁止依赖：** ArcticDB、gs-quant、zipline / zipline-reloaded。

## Quick start (Phase 1)

```bash
cd a-share-paper-trading
# Prefer Python 3.10–3.12 (Docker uses 3.10). macOS LightGBM needs OpenMP:
#   brew install libomp
# or point DYLD_LIBRARY_PATH at an existing libomp (e.g. Anaconda's).
python3.12 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e ".[dev]"

cp .env.example .env
./scripts/bootstrap_cn_data.sh
python -m app.main smoke-qlib
./scripts/run_phase1_backtest.sh
```

**macOS note:** if `import lightgbm` fails with `libomp.dylib` missing, run `brew install libomp`. Do **not** export Anaconda into `DYLD_LIBRARY_PATH` (breaks NumPy). `run_phase1_backtest.sh` can symlink Anaconda’s `libomp` into `/opt/homebrew/opt/libomp/lib/` as a fallback.

成功标志（验收 A1）：

- `qlib.init(..., region=REG_CN)` 可用
- `smoke-qlib` 打印非空交易日历长度
- `run_phase1_backtest.sh` 在 `mlruns/` 产出 SigAna/PortAna 相关产物，并写入 `artifacts/phase1/qlib_ana.json`

## Data license note（核对日期 2026-12-07）

- 官方 Qlib 中国数据包可能因数据安全政策暂时不可用；不得假设 `python -m qlib.cli.data qlib_data` 一定可用。来源：[microsoft/qlib](https://github.com/microsoft/qlib)。
- 默认 bootstrap 使用社区包 [chenditc/investment_data](https://github.com/chenditc/investment_data) 的 `qlib_bin.tar.gz`。
- **LICENSE 核对：** 该仓库为 **Apache-2.0**（2026-12-07 查阅）。个人研究用途通常可接受；商用 / 再分发前请自行复核其 LICENSE 与 README。
- 禁止爬取付费终端或未授权镜像站。

## Official Qlib facts（写入实现注释）

- `REG_CN`：`trade_unit=100`，`limit_threshold=0.095`（以 `qlib/config.py` 源码为准）。
- 默认 `Exchange` 成本为近似，**不是**完整印花税 / T+1 股份账本；Phase 2 `PaperBroker` 才是纸面合规口径。

## Layout

见规格文档 `../a-share-paper-trading-plan.md` §5。核心入口：

- `python -m app.main smoke-qlib`
- `python -m app.main backtest`
- `python -m app.main status`
- `python -m app.main export-pred`（mlruns → `data/models/pred_latest.parquet`）
- `python -m app.main daily-run --date 2020-01-02`（优先 Qlib 行情；无则 fixture）
- `python -m app.main daily-run --smoke --date 2024-01-02`
- `python -m app.main minimax-smoke` / `factor-probe`
- `./scripts/bootstrap_cn_data.sh`
- `./scripts/run_phase1_backtest.sh`
- `./scripts/smoke_docker.sh`

### Phase 2 smoke

```bash
python -m app.main daily-run --smoke --date 2024-01-02
# → artifacts/2024-01-02/daily_report.md + data/ledger/paper.sqlite3

# Docker（默认 Dockerfile.smoke = PaperBroker 日环，无需 pyqlib）
# 需 OrbStack / Docker Desktop 已启动；基座镜像走 AWS Public ECR（绕开 Docker Hub）
docker compose -f docker/docker-compose.yml build
docker compose -f docker/docker-compose.yml run --rm runner
# 完整含 pyqlib 的镜像（网络需能访问 PyPI；建议 --network=host）:
# DOCKERFILE=docker/Dockerfile docker build --network=host -f docker/Dockerfile -t a-share-paper-trading:full .
```

PaperBroker 单测覆盖 T+1、涨跌停、整手、停牌、印花税、ETF T+0/T+1、最低佣金、禁止卖空。

### Phase 3 — MiniMax + RD-Agent

- **唯一 Chat LLM：MiniMax**（`https://api.minimax.cn/v1`；国际站 `api.minimax.io`）。禁止默认 `api.openai.com` / `api.anthropic.com`。
- Embedding 与 Chat 分离（示例 SiliconFlow + `litellm_proxy/...`），见 `docker/rdagent.env.example`。
- RD-Agent **不**替代 `daily-run`；合并步骤见 `configs/rdagent/merge_guide.md`。
- 成本：免费档约 20 RPM / 1M TPM；充值约 200 RPM / 10M TPM。短循环优先 `fin_factor` / `MiniMax-M3.1-Flash`；定价见 [MiniMax pricing](https://platform.minimax.cn/docs/pricing/overview)。

```bash
pip install -e ".[dev,llm]"
# 在 .env 填入 MINIMAX_API_KEY 后：
python -m app.main minimax-smoke

# RD-Agent 镜像（可选 profile）
cp docker/rdagent.env.example docker/rdagent.env   # 填密钥
docker compose -f docker/docker-compose.yml --profile rdagent build rdagent
# 受控短跑示例（需密钥；勿长跑以免账单爆炸）
# docker compose -f docker/docker-compose.yml --profile rdagent run --rm rdagent \
#   bash -lc 'rdagent fin_factor'
```

LiteLLM 对 `MiniMax-M4` 是否需要 `openai/` 前缀属开放问题（Q1）：先用 `MiniMax-M4` 做最小 `completion`；失败再试 `openai/MiniMax-M4`，并把最终可用值写入 `configs/rdagent/resolved_models.yaml`。

完整 RD-Agent 镜像（`rdagent==1.0.0`，需 `litellm>=1.73`）：

```bash
# OrbStack / Docker 引擎必须 Running；若 VM 因 Clash SOCKS :7897 崩溃，先关「系统代理」再 orb start
./scripts/build_rdagent_image.sh
# 可选离线预取: PREFETCH=1 ./scripts/build_rdagent_image.sh
docker compose -f docker/docker-compose.yml --profile rdagent run --rm rdagent bash -lc 'rdagent --help'
```

### 手机 Grok Bot + 云端（Cloud Agent）

纸面交易在云端检出运行；手机官方 Grok Bot App 对话。工程见 `paper-trading-bot/`，本机账本打包：`./scripts/sync_to_cloud_seed.sh`。步骤见 `使用说明书.md` §8.1。

### Phase 4 — alphalens-reloaded（可选补充分析）

Qlib SigAna/PortAna 仍是主路径；alphalens 只补 IC / 分位数收益报告。

```bash
pip install -e '.[alphalens]'
python -m app.main alphalens-report --max-assets 80
# → artifacts/phase4/alphalens_report.md + alphalens_summary.json
```

仍 **不**引入 zipline / ArcticDB / gs-quant。

## Config

- `configs/app.yaml` — 路径、`init_cash`、universe、数据源
- `configs/qlib/workflow_lightgbm_alpha158.yaml` — LightGBM Alpha158（`account` = `init_cash`）
- `configs/fees.yaml` / `boards.yaml` / `etf_rules.yaml` — Phase 2 PaperBroker（已预置，含核对日期注释）

环境变量见 `.env.example`。任何 LLM 默认端点不得指向 `api.openai.com` / `api.anthropic.com`（Phase 3 仅 MiniMax）。

## Disclaimer

本仓库仅供量化研究与规则级纸面仿真。报告与回测结果不构成投资建议，不代表实盘可成交（滑点、排队、部分成交、涨停打开等未建模）。
