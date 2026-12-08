# A 股 / ETF 模拟交易沙盒 — Cursor 可执行实现规格

| 字段 | 内容 |
| --- | --- |
| 文档日期 | 2026-12-07（Asia/Shanghai） |
| 目标读者 | Cursor（或等价编码代理）与维护者 Richard Jiang |
| 交付物 | 可 Docker 定时运行的 **纸面（paper）** 模拟交易系统；**非**实盘、**非**投资建议 |
| 语言约定 | 正文中文；类名、配置键、命令、路径保持英文反引号原文 |

---

## 0. 声明与非目标（必读）

### 0.1 这是什么

研究 / 纸面交易沙盒：用 Qlib 做因子与信号，用自研 `PaperBroker` 按 A 股与场内 ETF 规则记账，用 Docker Compose + cron/定时任务日频自动跑通「更新数据 → 推理/生成订单 → 模拟成交 → 记账 → 写报告」。

### 0.2 这不是什么（Non-goals）

- **不是**实盘交易、券商下单、同花顺 / 券商 API 对接。
- **不是**投资建议，不替代同花顺每月约 1,000 元宽基定投主线。
- **不是**把六库硬拼成一个巨石；v1 **禁止**引入 zipline / ArcticDB / gs-quant。
- **不是**美股 / 港股功能；仅大陆 A 股股票 + 场内 ETF（及为数据服务所需的指数成分）。
- **不是**用爬虫抓取付费终端（同花顺、Wind、东方财富付费等）数据。
- **不是**把官方 `qlib-server` compose 当作本系统调度环；那是数据服务，本系统自建镜像与调度。

### 0.3 范围一句话

**分析方案融合** = 以 Qlib（`Alpha158` + `qrun` workflow + `SigAnaRecord` / `PortAnaRecord`）为骨干；可选 `alphalens-reloaded` 做因子 IC/分组补充报告；后期用 RD-Agent（`fin_quant`）+ **仅 MiniMax API** 自动迭代因子/模型。模拟成交规则由自研 `PaperBroker` 覆盖 Qlib 默认 `Exchange` / `ST_CASH` 的不足（尤其 T+1 股份交收、分板块涨跌停、ETF 费用与回转）。

---

## 1. 术语表

| 术语 | 含义 |
| --- | --- |
| Paper / 模拟交易 | 只记账、不下真实订单 |
| `REG_CN` | Qlib 中国市场区域快捷配置（`trade_unit=100`, `limit_threshold=0.095`） |
| `Alpha158` | Qlib 内置 158 维日频技术因子集 |
| `qrun` | Qlib CLI：按 YAML 跑通数据→训练→回测→分析 |
| `SigAnaRecord` / `PortAnaRecord` | Qlib 信号分析 / 组合分析记录器 |
| `TopkDropoutStrategy` | Qlib 常见 Top-K 选股 + dropout 策略 |
| `PaperBroker` | 本项目自研规则级模拟券商与账本 |
| T+1 股份 | 当日买入的股份下一交易日才可卖；当日卖出所得现金当日可再买 |
| 场内 ETF | 交易所竞价买卖的 ETF 份额（本项目主路径）；不含场外申赎主路径（可后续扩展） |
| RD-Agent `fin_quant` | 因子+模型联合自动研发场景，默认绑定 Qlib `cn_data` / CSI300 / Alpha158 |
| MiniMax | 本项目唯一允许的 LLM API 提供方 |

---

## 2. 目标与成功标准

### 2.1 产品目标

1. 设定初始资金 `init_cash`，按可配置费率与 A 股/ETF 规则做日频纸面交易。
2. Docker 内自动日循环：数据更新 → 信号/订单 → 模拟成交 → 持仓/现金/净值 → Markdown/JSON 报告。
3. 分析骨干来自 Qlib；后期可选 RD-Agent + MiniMax；不重复造因子引擎。
4. 分阶段可停：Phase 1 单独可用；不必一次做完全部。

### 2.2 验收总览（细节见 §12）

| ID | 验收项 |
| --- | --- |
| A1 | `qlib.init(..., region=REG_CN)` + 合法 `cn_data` + 官方 LightGBM Alpha158 workflow 能出回测报告 |
| A2 | `PaperBroker` 单测覆盖：T+1、整手、涨跌停拒单、停牌、费率、ETF 无印花税、初始资金 |
| A3 | `docker compose up` 后定时任务至少完整跑通一日纸面循环并落盘报告 |
| A4 | 配置中无 OpenAI/Anthropic 密钥要求；LLM 仅 MiniMax（Phase 3） |
| A5 | 依赖清单不含 ArcticDB / gs-quant / zipline（含 reloaded） |

---

## 3. 开源组件取舍（强制）

| 组件 | 仓库 | v1 | 角色 |
| --- | --- | --- | --- |
| **Qlib** | https://github.com/microsoft/qlib | **必选** | 数据格式、Alpha158、模型、`qrun`、SigAna/PortAna；`REG_CN` 近似规则 |
| **RD-Agent** | https://github.com/microsoft/RD-Agent | **Phase 3** | `fin_quant` / `fin_factor` / `fin_model`；Docker 作 codegen 沙箱，不是本系统调度环 |
| **alphalens-reloaded** | https://github.com/stefan-jansen/alphalens-reloaded | **Phase 4 可选** | 因子 IC / 分组收益报告；与 Qlib 分析重叠时可不装 |
| zipline / zipline-reloaded | quantopian / stefan-jansen | **排除** | 事件驱动回测与 Qlib 重叠；A 股规则需大量改造 |
| ArcticDB | man-group/ArcticDB | **排除** | 时序存储；v1 用 Qlib bin + 本地 Parquet/SQLite 即可 |
| gs-quant | goldmansachs/gs-quant | **排除** | 机构定价/风险；依赖机构接口，与个人 A 股纸面无关 |
| alphalens（原版） | quantopian/alphalens | **排除** | 停更；若用则用 reloaded |

**Cursor 实现约束：** `requirements*.txt` / `pyproject.toml` / Dockerfile 不得安装被排除组件，除非用户书面改本规格。

### 3.1 官方结论（须写入代码注释或 README）

- Qlib 官方中国数据包因数据安全政策**暂时停用**；社区示例见 README：`chenditc/investment_data` 的 `qlib_bin.tar.gz`。官方包恢复前不得假设 `python -m qlib.cli.data qlib_data` 一定可用。来源：https://github.com/microsoft/qlib
- Qlib `REG_CN`：`trade_unit=100`，`limit_threshold=0.095`（源码 `qlib/config.py`）；文档表偶写 0.099，**以源码为准**。https://github.com/microsoft/qlib/blob/main/qlib/config.py
- Qlib `Exchange` 默认 `open_cost=0.0015`、`close_cost=0.0025`、`min_cost=5.0`，是近似成本，**不是**完整印花税/过户费拆分，也**不是**完整 T+1 股份账本。
- RD-Agent 金融场景默认：`provider_uri=~/.qlib/qlib_data/cn_data`，`market=csi300`，`benchmark=SH000300`，特征含 Alpha158，策略 `TopkDropoutStrategy`。文档：https://github.com/microsoft/RD-Agent/blob/main/docs/scens/quant_agent_fin.rst

---

## 4. 系统架构

### 4.1 逻辑架构（Mermaid）

```mermaid
flowchart TB
  subgraph schedule [Scheduler of_daily_runner]
    Cron[cron / APScheduler]
  end

  subgraph ingest [data_ingest]
    LegalSrc[合法数据源 Tushare/Baostock/社区包]
    Converter[转为 Qlib bin + 元数据]
    Meta[instruments / calendar / board / etf_flags]
  end

  subgraph research [qlib_research]
    Alpha158[Alpha158 / 自定义因子]
    Model[LightGBM 等模型]
    Pred[预测分数 pred.pkl]
    QAna[SigAna / PortAna]
  end

  subgraph decision [order_gen]
    Strat[策略: TopK / 权重目标]
    Orders[OrderIntent JSON]
  end

  subgraph sim [paper_broker]
    Rules[规则引擎 T+1 涨跌停 整手 停牌]
    Fees[费率表]
    Ledger[现金与持仓账本 SQLite]
    Fills[成交与拒单日志]
  end

  subgraph out [reports]
    DailyMD[daily_report.md]
    NavJSON[nav.json / positions.parquet]
  end

  subgraph later [Phase3_optional]
    RDA[RD-Agent fin_quant]
    MM[MiniMax Chat Completions]
    Emb[独立 Embedding 提供方]
  end

  Cron --> LegalSrc --> Converter --> Alpha158 --> Model --> Pred --> Strat --> Orders
  Meta --> Rules
  Orders --> Rules --> Fees --> Ledger --> Fills --> DailyMD
  Ledger --> NavJSON
  Pred --> QAna
  RDA --> MM
  RDA --> Alpha158
  Emb --> RDA
```

### 4.2 日频数据流（顺序固定）

1. **日历判断**：若非 A 股交易日则退出 0（写 skip 日志）。
2. **数据增量更新**：拉取合法源 → 校验 → 写入 `data/qlib/cn_data` 与 `data/meta/`。
3. **特征与推理**：加载最新模型或重新 `qrun`（由配置 `run_mode=infer|retrain_weekly` 决定）→ 产出当日截面预测。
4. **生成订单**：策略把预测转为 `OrderIntent[]`（目标权重或目标股数）。
5. **PaperBroker.step(session_date)**：校验规则 → 成交/拒单 → 更新账本 → 按收盘价盯市。
6. **报告**：净值、持仓、成交、拒单原因、相对基准（如沪深300）的简易对比。
7. **落盘与保留**：`artifacts/YYYY-MM-DD/` + 滚动 `latest/` 软链。

### 4.3 进程与镜像边界

| 服务名 | 职责 | 是否常驻 |
| --- | --- | --- |
| `scheduler` | 触发日任务；也可用宿主机 cron 调 `runner` | 常驻或宿主机 cron |
| `runner` | 单次完整日循环入口 `python -m app.jobs.daily_run` | 一次性容器 |
| `qlib_runtime` | 与 runner 同镜像即可；不必单独服务 | — |
| `rdagent`（Phase 3） | 按需启动的因子/模型研发任务 | 按需 |
| `rdagent_sandbox` | RD-Agent 官方式 codegen Docker（嵌套 Docker 或 DinD，见 §10） | 按需 |

**不要**把 `pyqlib/qlib_image_stable` 或 `qlib-server` 当作本系统唯一镜像；可作参考，但本规格要求自建 `Dockerfile` 以钉死依赖与入口。

---

## 5. 仓库目录树（目标结构）

实现时创建如下结构（名称勿随意改，便于 Cursor 对照验收）：

```text
a-share-paper-trading/
├── README.md
├── LICENSE
├── pyproject.toml                 # 或 requirements.txt + requirements-dev.txt
├── .env.example
├── .gitignore
├── configs/
│   ├── app.yaml                   # 全局：路径、调度、init_cash、universe
│   ├── fees.yaml                  # 费率表
│   ├── boards.yaml                # 板块涨跌停 / 最小申报单位
│   ├── etf_rules.yaml             # ETF 回转与费用覆盖
│   ├── qlib/
│   │   └── workflow_lightgbm_alpha158.yaml
│   └── strategies/
│       └── topk_dropout.yaml
├── docker/
│   ├── Dockerfile                 # 主运行镜像
│   ├── Dockerfile.rdagent         # Phase 3
│   ├── docker-compose.yml
│   ├── crontab
│   └── entrypoint.sh
├── src/
│   └── app/
│       ├── __init__.py
│       ├── main.py                # CLI: daily-run / backtest / broker-replay
│       ├── config.py              # 加载 YAML + env
│       ├── calendar/
│       │   └── cn_calendar.py     # 交易日判断
│       ├── data_ingest/
│       │   ├── base.py
│       │   ├── community_pack.py  # 社区 qlib bin 安装/校验
│       │   ├── tushare_source.py  # 可选，需 token
│       │   ├── baostock_source.py # 可选
│       │   └── qlib_converter.py
│       ├── meta/
│       │   ├── instruments.py     # 股票/ETF 列表与板块标签
│       │   └── corporate_actions.py  # Phase 2+ 占位：分红送转（可先不做复权外逻辑）
│       ├── research/
│       │   ├── qlib_init.py
│       │   ├── run_workflow.py
│       │   ├── predict.py
│       │   └── analyze.py         # SigAna/PortAna 封装
│       ├── strategy/
│       │   ├── base.py
│       │   └── topk_dropout.py
│       ├── broker/
│       │   ├── models.py          # OrderIntent, Fill, Position, CashLedger
│       │   ├── rules.py           # T+1、涨跌停、整手、停牌
│       │   ├── fees.py
│       │   ├── paper_broker.py
│       │   └── store.py           # SQLite
│       ├── jobs/
│       │   └── daily_run.py
│       ├── report/
│       │   └── daily_report.py
│       └── llm/                   # Phase 3
│           └── minimax_client.py
├── tests/
│   ├── unit/
│   │   ├── test_fees.py
│   │   ├── test_rules_t1.py
│   │   ├── test_rules_limit.py
│   │   ├── test_lot_size.py
│   │   └── test_etf_stamp.py
│   ├── integration/
│   │   └── test_daily_run_smoke.py
│   └── fixtures/
│       └── tiny_quotes.csv
├── scripts/
│   ├── bootstrap_cn_data.sh
│   ├── run_phase1_backtest.sh
│   └── smoke_docker.sh
├── data/                          # gitignore 内容；compose 挂载
│   ├── qlib/cn_data/
│   ├── meta/
│   ├── models/
│   └── ledger/
└── artifacts/                     # 报告输出；gitignore
    └── YYYY-MM-DD/
```

---

## 6. 模块职责与接口

### 6.1 配置 `app/config.py`

- 读取 `configs/app.yaml`，环境变量覆盖同名键（见 §9）。
- 校验：`init_cash > 0`；`region == cn`；`live_trading` 必须为 `false`（若出现 `true` 则拒绝启动）。

`configs/app.yaml` 示例：

```yaml
app:
  name: a-share-paper-trading
  timezone: Asia/Shanghai
  live_trading: false

paths:
  qlib_provider_uri: /data/qlib/cn_data
  meta_dir: /data/meta
  ledger_db: /data/ledger/paper.sqlite3
  artifacts_dir: /artifacts
  models_dir: /data/models

paper:
  init_cash: 1000000.0
  account_id: default
  deal_price: close          # close | open | vwap（v1 仅实现 close）
  allow_short: false
  allow_margin: false

universe:
  market: csi300             # csi300 | csi500 | custom
  include_etf: true
  etf_whitelist: []          # 空=用 meta 中 is_etf 且 status=active；或显式代码列表
  benchmark: SH000300

schedule:
  run_time_local: "18:30"    # 收盘后
  skip_non_trading_day: true

research:
  workflow_config: configs/qlib/workflow_lightgbm_alpha158.yaml
  run_mode: infer            # infer | retrain_weekly
  retrain_weekday: 6         # 周一=0 … 周日=6；示例周六重训

data_source:
  primary: community_pack    # community_pack | tushare | baostock
  community_pack_url: https://github.com/chenditc/investment_data/releases/latest/download/qlib_bin.tar.gz
  # 使用社区包前必须人工核对其 LICENSE；见 §13
```

### 6.2 数据接入 `data_ingest`

#### 契约

```text
Input:  配置的数据源 + 上次成功同步水位（watermark）
Output: 
  - Qlib 目录结构可用（calendars/features/instruments）
  - meta/instruments.parquet 列见下
  - meta/sync_watermark.json
```

`instruments.parquet` 最小列：

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `instrument` | str | Qlib 风格，如 `SH600000` / `SZ000001` / `SH510300` |
| `exchange` | str | `SSE` / `SZSE` / `BSE` |
| `board` | str | `main` / `chinext` / `star` / `bse` / `etf` |
| `is_st` | bool | 是否风险警示（*ST/ST）；随日变更则用日频表） |
| `is_etf` | bool | |
| `etf_subtype` | str\|null | `equity` / `bond` / `gold` / `cross_border` / `money` / `other` |
| `lot_size` | int | 申报数量步长相关；见规则表 |
| `min_shares` | int | 最小买入数量 |
| `status` | str | `active` / `delisted` / `suspended_static` |
| `list_date` | date\|null | 用于「上市初五日无涨跌幅」等规则 |

**合法数据源（择一或组合）：**

1. **社区 Qlib bin 包**（快速启动）：`chenditc/investment_data` release。使用前检查该仓库 LICENSE 与个人用途是否匹配；在 README 记录核对日期与结论。
2. **Tushare Pro**：https://tushare.pro/document/1?doc_id=405 — 需积分/权限；遵守其用户协议；token 仅来自环境变量。
3. **Baostock**：http://baostock.com/ — 遵守其条款。
4. **AkShare**：若提及，仅可标注为学术/非商业场景参考；**默认不作为本项目生产数据源**，除非用户确认用途符合其许可。

**禁止：** 爬取付费行情终端、破解客户端、未授权镜像站。

#### `bootstrap_cn_data.sh` 行为

```bash
# 伪代码步骤（实现为真实 bash）
# 1. mkdir -p "$QLIB_DATA"
# 2. 若 primary=community_pack：wget URL → tar 到 $QLIB_DATA
# 3. 写 meta 占位（可从 instruments 推导板块：688→star，300→chinext，60/00→main，51/15/56/58 等→etf 需再细分）
# 4. python -c "import qlib; from qlib.constant import REG_CN; qlib.init(...); print('ok')"
```

### 6.3 Qlib 研究层 `research`

`qlib_init.py`：

```python
import qlib
from qlib.constant import REG_CN

def init_qlib(provider_uri: str) -> None:
    qlib.init(provider_uri=provider_uri, region=REG_CN)
```

`run_workflow.py`：封装调用等价于：

```bash
cd /app && qrun configs/qlib/workflow_lightgbm_alpha158.yaml
```

注意：不要在含顶层包名冲突的目录下直接乱 import；官方提醒勿在 Qlib 仓库根目录以错误方式 import。

`predict.py` 输出契约 `PredictionFrame`：

| 列/字段 | 说明 |
| --- | --- |
| `datetime` | 交易日 |
| `instrument` | 代码 |
| `score` | 越高越看多（与训练标签方向一致） |

落盘：`/data/models/pred_latest.parquet`。

`analyze.py`：对回测结果调用 Qlib 的信号/组合分析，把关键指标写入 `artifacts/.../qlib_ana.json`（IC、年化、最大回撤等——以 Qlib 实际输出字段为准，勿臆造指标名；若字段变更以当前 Qlib 版本文档为准）。

### 6.4 策略 `strategy`

`OrderIntent`：

```python
from dataclasses import dataclass
from typing import Literal

@dataclass(frozen=True)
class OrderIntent:
    instrument: str
    side: Literal["buy", "sell"]
    # v1：按股数下单；策略层负责把目标权重换成股数
    quantity: int
    order_type: Literal["market_close"] = "market_close"
    reason: str = ""
```

`TopkDropout` v1 行为（与 RD-Agent/Qlib 常见设定对齐、可配置）：

- 每个调仓日：对可交易股票按 `score` 降序。
- 持有 top_k；对已持有但不在 top 的标的卖出；对新进买入。
- `n_drop`：从持仓中随机或按分数尾部丢弃以降低换手（实现时优先「分数尾部丢弃」，随机需固定 seed）。
- ETF：若 `include_etf`，ETF 可走同一套分数（若无模型分数则 Phase 1 可仅股票；ETF 纸面规则仍要实现并单测）。

### 6.5 PaperBroker（核心）

#### 状态

- `cash_available`：可用现金
- `positions[instrument]`：`qty_total`, `qty_sellable`（T+1）, `avg_cost`
- `pending_sellable`：今日买入 → 下一交易日转入 `qty_sellable`
- `nav`：现金 + Σ(持仓×盯市价)

#### `step(trade_date, intents, quotes, instruments_meta) -> StepResult`

伪代码顺序（必须按此顺序实现）：

```text
1. 将「上一交易日买入待解锁」份额加入 qty_sellable
2. 对 intents 排序：先 sell 后 buy（释放现金）
3. 对每个 intent：
   a. 查 meta / quote；无行情或 close 为 NaN → 拒单 SUSPENDED_OR_NO_QUOTE
   b. 涨跌停不可买/卖（见规则）→ 拒单 LIMIT_UP / LIMIT_DOWN
   c. 卖出：quantity <= qty_sellable，且符合零股一次性卖出规则
   d. 买入：数量满足 min_shares / lot 规则；现金足够（含预估费用）
   e. 成交价 = quote[deal_price]（v1=close）
   f. 计费 → 扣/增现金 → 更新持仓
4. 盯市更新 nav；写 fills / rejects / snapshot
```

#### SQLite 表（最小）

- `accounts(account_id, init_cash, created_at)`
- `cash_ledger(id, account_id, trade_date, cash_available, nav)`
- `positions(account_id, trade_date, instrument, qty_total, qty_sellable, avg_cost, mtm_price)`
- `orders(id, trade_date, instrument, side, qty, status, reject_code, reason)`
- `fills(id, order_id, price, qty, commission, stamp_duty, transfer_fee, other_fee)`

---

## 7. 交易规则表（PaperBroker 必须实现）

> 规则会变更。下表按 **2026-12-07** 可核验的公开信息整理；实现必须以 **可配置 YAML** 为准，并在 README 写「核对日期」。2026-07-06 起沪深北交所交易规则修订已生效（含主板风险警示股涨跌幅调整、盘后固定价格扩容、沪市基金收盘集合竞价等）。权威入口：上交所 / 深交所 / 北交所交易规则页面；投资者教育汇总可参考券商公开整理（如银河证券投资者教育页）。

### 7.1 股份交收与现金

| 规则 | 股票 | 场内 ETF |
| --- | --- | --- |
| 买入后可否当日卖出 | 否（T+1 股份） | 多数股票 ETF：否；见 `etf_subtype` 回转表 |
| 卖出所得现金当日可否再买 | 是 | 是 |
| 默认禁止融资融券 / 卖空 | 是（`allow_short=false`） | 同左 |

### 7.2 涨跌幅（竞价交易，常态）

| `board` / 情形 | 涨跌幅限制 | 配置键建议 |
| --- | --- | --- |
| `main` 非 ST | 10% | `limit_pct: 0.10` |
| `main` + `is_st` | **10%**（2026-07-06 起由 5% 调整为 10%；勿再写死 5%） | `limit_pct_st_main: 0.10` |
| `chinext` | 20% | `limit_pct: 0.20` |
| `star` | 20% | `limit_pct: 0.20` |
| `bse` | 30% | `limit_pct: 0.30` |
| 上市初期等无涨跌幅 | 前 5 个交易日等（主板/创业板/科创板等，以交易所现行规则为准） | `no_limit_first_n_sessions: 5` |
| `etf` | 多数跟随标的类型，常见 10%；以 ETF 合约与交易所公告为准 | `etf_default_limit_pct: 0.10` |

Qlib `limit_threshold=0.095` 是**统一近似**；PaperBroker **不得**只用 0.095，必须按板块/ST 使用上表。

**涨跌停成交策略（v1）：**

- 若 `close` 达到涨停且 `side=buy` → 拒单 `LIMIT_UP`（简化：不建模排板概率）。
- 若 `close` 达到跌停且 `side=sell` → 拒单 `LIMIT_DOWN`。
- 判定：`abs(close/pre_close - 1) >= limit_pct - eps`（`eps=1e-6`），并结合行情源涨跌停价字段（若有则优先）。

### 7.3 申报数量

| 品种 | 买入最小单位 | 增量 | 卖出零股 |
| --- | --- | --- | --- |
| 沪深主板 / 创业板股票 | 100 股 | 100 | 不足 100 须一次性卖出 |
| 科创板 | 200 股起 | 1 股 | 按交易所规则一次性处理余额 |
| 北交所 | 100 股起 | 1 股 | 按北交所规则 |
| 场内 ETF | 100 份起（1 手） | 100 | 参照基金交易规则 |

v1 若不支持北交所/科创板，须在 `universe` 过滤并在日志声明；推荐 v1：**沪深主板 + 创业板 + 常见 ETF**，科创/北交所 Phase 2.1 打开。

### 7.4 费用（可配置，下列为默认建议值）

来源需在 `fees.yaml` 注释中写明核对日期；印花税自 2023-08-28 起证券交易印花税减半为成交金额的 **0.05%**，且仍为**卖出单边**（以财政部/税务总局公告为准）。

```yaml
# configs/fees.yaml
stock:
  commission_rate: 0.0003      # 券商佣金，双向；可改
  commission_min: 5.0          # 单笔最低佣金；若券商「免五」则设 0
  stamp_duty_rate: 0.0005      # 仅卖出
  transfer_fee_rate: 0.00001   # 过户费，双向（沪深已统一量级；按你券商账单校准）
  # 经手费/证管费：v1 可并入 commission_rate，避免重复计
etf:
  commission_rate: 0.0003
  commission_min: 5.0
  stamp_duty_rate: 0.0         # 场内 ETF 通常不征印花税
  transfer_fee_rate: 0.0       # 常见为 0；若账单有则改
```

计费公式（单笔）：

```text
commission = max(turnover * commission_rate, commission_min)  # 若 min=0 则不取 max
stamp = turnover * stamp_duty_rate if side==sell and stamp_duty_rate>0 else 0
transfer = turnover * transfer_fee_rate
fee_total = commission + stamp + transfer
买入现金减少 = turnover + fee_total
卖出现金增加 = turnover - fee_total
```

### 7.5 ETF 回转（`etf_rules.yaml`）

上交所投资者问答要点：部分 ETF 支持 T+0（如债券、黄金、跨境、货币等）；**股票 ETF 为 T+1**。https://www.sse.com.cn/assortment/fund/etf/question/

```yaml
turnover:
  equity: T+1
  bond: T+0
  gold: T+0
  cross_border: T+0
  money: T+0
  other: T+1          # 未知则保守 T+1
```

**v1 范围：** 只做**二级市场买卖**模拟；一级市场实物/现金申赎、IOPV 套利 **不做**（文档标明 future）。

### 7.6 停牌与集合竞价

| 项 | v1 | 说明 |
| --- | --- | --- |
| 停牌 | 必须 | `close` NaN 或 `suspended=True` → 不可买卖 |
| 开盘/收盘集合竞价微观结构 | 不做 | 日频 `deal_price=close` 近似 |
| 盘后固定价格交易 | 不做 | 可 Phase 2.2 |
| 价格笼子 | 不做 | 日频市价收盘假定已在合法范围 |

### 7.7 与 Qlib 默认回测的关系

- Phase 1：允许先用 Qlib 内置 `Exchange` 跑通学习向回测（接受其近似）。
- Phase 2 起：**对外「模拟交易」口径以 PaperBroker 为准**；Qlib PortAna 可作对照，不作为合规规则源。

---

## 8. Docker Compose 与调度

### 8.1 `docker/docker-compose.yml`（示意，须可直接改到能跑）

```yaml
services:
  runner:
    build:
      context: ..
      dockerfile: docker/Dockerfile
    image: a-share-paper-trading:local
    env_file:
      - ../.env
    volumes:
      - ../data:/data
      - ../artifacts:/artifacts
      - ../configs:/app/configs:ro
    working_dir: /app
    # 默认定时服务；也可 command 覆盖为单次任务
    command: ["/app/docker/entrypoint.sh", "daemon"]

  # 可选：仅手动
  # docker compose run --rm runner python -m app.main daily-run
```

### 8.2 卷

| 卷/绑定 | 容器路径 | 内容 |
| --- | --- | --- |
| `./data` | `/data` | qlib bin、meta、models、sqlite |
| `./artifacts` | `/artifacts` | 日报 |
| `./configs` | `/app/configs` | 配置（只读） |

### 8.3 `entrypoint.sh`

- `daemon`：安装 cron（`18:30` Asia/Shanghai）或内置 APScheduler；健康检查写 `/tmp/healthy`。
- `once`：执行一次 `python -m app.main daily-run` 后退出。

### 8.4 Dockerfile 要点

- 基础镜像：`python:3.10-slim-bookworm`（与 RD-Agent 文档测试的 3.10/3.11 对齐）。
- 系统依赖：`build-essential`、`git`、`curl`、`tzdata`；`TZ=Asia/Shanghai`。
- Python：`pyqlib`（钉版本，写入 lock）、`pandas`、`numpy`、`pyyaml`、`sqlalchemy` 或标准库 `sqlite3`、`pyarrow`、`lightgbm` 等。
- **不要**默认 `pip install arcticdb zipline gs-quant`。
- 非 root 用户运行。

### 8.5 资源建议

- Phase 1–2：2–4 CPU，4–8 GB RAM，磁盘 ≥ 20 GB（数据+产物）。
- Phase 3 RD-Agent：按官方场景可能需要更多 RAM/GPU；无 GPU 时在配置中关 GPU 并降低模型规模。

---

## 9. 环境变量

`.env.example`（无真实密钥）：

```bash
# ---- 应用 ----
APP_TZ=Asia/Shanghai
INIT_CASH=1000000
QLIB_PROVIDER_URI=/data/qlib/cn_data
LEDGER_DB=/data/ledger/paper.sqlite3
LIVE_TRADING=false

# ---- 数据源（按需）----
DATA_SOURCE_PRIMARY=community_pack
TUSHARE_TOKEN=
BAOSTOCK_USER=
BAOSTOCK_PASSWORD=

# ---- MiniMax（Phase 3；中国区优先）----
# 文档：https://platform.minimax.cn/docs/api-reference/text-openai-api
# 国际站文档：https://platform.minimax.io/docs/api-reference/text-openai-api
MINIMAX_API_KEY=
MINIMAX_BASE_URL=https://api.minimax.cn/v1
MINIMAX_CHAT_MODEL=MiniMax-M4
# 兼容 OpenAI SDK / LiteLLM 常见变量名（二选一映射即可）
OPENAI_API_KEY=${MINIMAX_API_KEY}
OPENAI_API_BASE=https://api.minimax.cn/v1
OPENAI_BASE_URL=https://api.minimax.cn/v1
CHAT_MODEL=MiniMax-M4

# ---- Embedding（RD-Agent 需要；MiniMax 文本 Chat 为主，Embedding 可能需独立提供方）----
# 官方 RD-Agent 示例使用独立 embedding（如 SiliconFlow + litellm_proxy 前缀）
# https://rdagent.readthedocs.io/en/stable/installation_and_configuration.html
# 开放问题：若你确认 MiniMax 账户已开通 OpenAI 兼容 embeddings，再改为 MiniMax；否则保留下方分离配置
LITELLM_PROXY_API_KEY=
LITELLM_PROXY_API_BASE=https://api.siliconflow.cn/v1
EMBEDDING_MODEL=litellm_proxy/BAAI/bge-m3
```

**国际站备用 Base URL：** `https://api.minimax.io/v1`（见国际文档）。中国大陆网络优先 `https://api.minimax.cn/v1`。

---

## 10. MiniMax 集成（唯一 LLM）

### 10.1 已核验事实（2026-12-07）

| 项 | 值 | 来源 |
| --- | --- | --- |
| 中国区 OpenAI 兼容 Base | `https://api.minimax.cn/v1` | https://platform.minimax.cn/docs/api-reference/text-openai-api |
| 国际区 OpenAI 兼容 Base | `https://api.minimax.io/v1` | https://platform.minimax.io/docs/api-reference/text-openai-api |
| Chat 路径 | `POST /v1/chat/completions` | 同上 |
| Auth | `Authorization: Bearer <API_KEY>` | 同上 |
| 模型 ID（文档 enum） | `MiniMax-M4`, `MiniMax-M3.1-Flash`, `MiniMax-M3` | 同上 |
| 推荐默认聊天模型 | `MiniMax-M4` | 文档示例 |
| Anthropic 兼容（可选） | `https://api.minimax.cn/anthropic` | https://platform.minimax.cn/docs/m-plan/other-tools |
| 国内标价（元/百万 tokens） | M4 输入 5 / 输出 20；M3.1-Flash 输入 1 / 输出 4 | https://platform.minimax.cn/docs/pricing/overview |
| 速率限制（语言） | 免费 20 RPM / 1M TPM；充值 200 RPM / 10M TPM | https://platform.minimax.cn/docs/guides/rate-limits |

**注意：**

- `temperature` / `top_p` 在 MiniMax OpenAI 兼容接口上会被忽略或固定；不要依赖调温度。
- `MiniMax-M4` / `MiniMax-M3.1-Flash` 不能 `thinking.disabled`；可用 `reasoning_effort`：`low|medium|high|xhigh|max`。
- 多轮 tool call 须保留完整 `response_message`（含 `tool_calls` 与 `reasoning_content`）。

### 10.2 应用内客户端（Phase 3 前也可先实现供冒烟）

```python
# src/app/llm/minimax_client.py
from openai import OpenAI
import os

def make_client() -> OpenAI:
    return OpenAI(
        api_key=os.environ["MINIMAX_API_KEY"],
        base_url=os.environ.get("MINIMAX_BASE_URL", "https://api.minimax.cn/v1"),
    )

def chat(messages, model=None):
    client = make_client()
    model = model or os.environ.get("MINIMAX_CHAT_MODEL", "MiniMax-M4")
    return client.chat.completions.create(
        model=model,
        messages=messages,
        reasoning_effort="high",
    )
```

**禁止**默认写入 OpenAI/Anthropic 官方地址或密钥变量作为主路径。

### 10.3 RD-Agent 接线

RD-Agent 默认 LiteLLM 后端，读 `.env` 中 `CHAT_MODEL`、`OPENAI_API_BASE`、`OPENAI_API_KEY` 等（见 https://rdagent.readthedocs.io/en/stable/installation_and_configuration.html 与仓库 `.env.example`）。

建议 Phase 3 的 `docker/Dockerfile.rdagent` 工作目录 `.env`：

```bash
CHAT_MODEL=MiniMax-M4
OPENAI_API_BASE=https://api.minimax.cn/v1
OPENAI_API_KEY=请填入MiniMax密钥
# Embedding：与 Chat 分离（推荐，因 RD-Agent DeepSeek 示例亦如此）
EMBEDDING_MODEL=litellm_proxy/BAAI/bge-m3
LITELLM_PROXY_API_KEY=请填入embedding提供方密钥
LITELLM_PROXY_API_BASE=https://api.siliconflow.cn/v1
```

启动：

```bash
rdagent fin_quant
# 或 fin_factor / fin_model
```

**开放问题（实现前用文档关闭）：** LiteLLM 对 `MiniMax-M4` 的模型名是否需要前缀（如 `openai/MiniMax-M4`）。解决步骤：在 RD-Agent 容器内用最小脚本调一次 `completion`；若失败，查 LiteLLM 提供商列表与 MiniMax 文档，将 `CHAT_MODEL` 改为 LiteLLM 要求的形式，并在本仓库 `configs/` 记录最终可用值。**不要编造未验证的 LiteLLM 前缀。**

RD-Agent 的 Qlib Docker（`rdagent/scenarios/qlib/docker/Dockerfile`）是**代码执行沙箱**，钉某一 Qlib commit；与本项目 `runner` 镜像分离。本项目调度环不要塞进该沙箱。

嵌套 Docker：若宿主机 compose 内再跑 RD-Agent 沙箱，需 `docker.sock` 挂载或 DinD，并在 README 写清安全风险（等价 root）。个人单机可接受；不要默认对多租户开放。

---

## 11. 分阶段实现（Cursor 检查清单）

### Phase 1 — Qlib CN 回测 + `init_cash`（可停点）

**目标：** 合法数据 + `REG_CN` + Alpha158 LightGBM workflow 跑通，理解成本与初始资金参数。

- [ ] 初始化仓库目录树与 `pyproject.toml` / lock
- [ ] 编写 `scripts/bootstrap_cn_data.sh`（社区包或文档允许的官方恢复方式）
- [ ] `app/research/qlib_init.py` + 冒烟打印交易日历长度
- [ ] 放入 `configs/qlib/workflow_lightgbm_alpha158.yaml`（以 Qlib `examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml` 为模板，改 `provider_uri`、`port_analysis_config.backtest.account`=`init_cash`）
- [ ] `scripts/run_phase1_backtest.sh` 成功生成 PortAna/SigAna 产物
- [ ] README：声明非投资建议；数据 LICENSE 核对记录
- [ ] **不**引入 PaperBroker Docker 定时（可先本地）

**退出标准：** A1 通过。

### Phase 2 — PaperBroker + Docker 日环

- [ ] 实现 `fees.yaml` / `boards.yaml` / `etf_rules.yaml` 加载
- [ ] 实现 `PaperBroker` + SQLite + 单测（§12）
- [ ] 实现 `strategy/topk_dropout.py` 读 `pred_latest.parquet` → `OrderIntent[]`
- [ ] 实现 `jobs/daily_run.py` 编排
- [ ] `Dockerfile` + `docker-compose.yml` + `entrypoint.sh`
- [ ] `artifacts/YYYY-MM-DD/daily_report.md` 生成
- [ ] ETF 白名单至少 1 只（如沪深300 ETF）走通费用与 T+1/T+0 分支单测

**退出标准：** A2、A3、A5 通过。

### Phase 3 — RD-Agent + MiniMax

- [ ] `minimax_client.py` 连通性测试（`chat.completions` 返回非空）
- [ ] RD-Agent `.env` 仅指向 MiniMax Chat；Embedding 按 §10.3
- [ ] 文档化：`fin_quant` 产出如何合并回 `configs/` 或因子 parquet
- [ ] 明确 RD-Agent **不**替代 daily runner
- [ ] 成本与 RPM/TPM 告警说明写入 README

**退出标准：** A4；至少完成一次受控的 `fin_factor` 或短轮 `fin_quant`（可用极小数据/少轮次配置，避免账单爆炸）。

### Phase 4 — 可选分析增强

- [ ] 评估 Qlib SigAna 是否已够用；若不够再加 `alphalens-reloaded` 报告脚本
- [ ] 仍 **不**引入 zipline / ArcticDB / gs-quant

---

## 12. 验收测试

### 12.1 单元测试（必须）

| 测试 | 断言 |
| --- | --- |
| `test_t1_cannot_sell_same_day` | 日 D 买入后，日 D 卖出同标的 → 拒单；日 D+1 可卖 |
| `test_sell_cash_reusable_same_day` | 日 D 卖出后，现金可当日买入另一标的 |
| `test_lot_size_main` | 买入 150 股主板 → 拒单；100 通过 |
| `test_limit_up_buy_rejected` | 涨停买入拒单 |
| `test_suspended_rejected` | NaN close 拒单 |
| `test_stamp_duty_stock_sell_only` | 股票卖出有印花税，买入无 |
| `test_etf_no_stamp` | ETF 卖出 stamp=0 |
| `test_etf_t0_subtype` | `bond` ETF 当日买可卖；`equity` ETF 不可 |
| `test_min_commission` | 极小成交额佣金 = `commission_min` |
| `test_init_cash_nav` | 空仓 nav == init_cash |
| `test_no_short` | 无持仓卖出拒单 |

### 12.2 集成 / 冒烟

```bash
# 宿主机
./scripts/bootstrap_cn_data.sh
./scripts/run_phase1_backtest.sh
./scripts/smoke_docker.sh   # compose build && compose run once
```

`smoke_docker.sh` 检查：

- 退出码 0
- 存在 `artifacts/.../daily_report.md`
- `ledger` 中有当日 `cash_ledger` 行

### 12.3 回归对照（建议）

同一预测序列下，Qlib PortAna 净值曲线与 PaperBroker 不必数值一致（规则不同），但方向大致可比；若差异巨大，检查是否错误地双重收费或未解锁 T+1。

---

## 13. 风险、法律与数据

1. **纸面 ≠ 实盘**：滑点、排队、部分成交、涨停打开等未建模。
2. **数据许可**：社区包、Tushare、Baostock、AkShare 许可不同；商用前自行核对。官方 Qlib CN 包停用期间不要用不明确来源的「网盘数据包」。
3. **密钥**：`.env` 不进 git；MiniMax / Tushare token 仅环境变量。
4. **监管与适当性**：本系统不处理创业板/科创板投资者适当性门槛；模拟账户默认「已假设可交易」，实盘不可如此假设。
5. **费用与规则漂移**：2026-07 交易规则修订已改变主板 ST 涨跌幅等；`boards.yaml` 必须可改且有核对日期。
6. **LLM 费用**：RD-Agent 可能大量调用模型；先设短循环与预算告警。
7. **嵌套 Docker 安全**：挂载 `docker.sock` 风险高，仅本地开发。

---

## 14. 开放问题（仅列当前无法写死者）

| ID | 问题 | 关闭方法 |
| --- | --- | --- |
| Q1 | LiteLLM 中 MiniMax 模型的最终 `CHAT_MODEL` 字符串是否需提供商前缀 | 容器内最小 `completion` 实验 + LiteLLM 文档 |
| Q2 | MiniMax 账户是否提供与 RD-Agent 兼容的 embeddings | 查 https://platform.minimax.cn 当前 API 列表；若无则固定 SiliconFlow（或其它）仅用于 embedding |
| Q3 | 社区 `investment_data` LICENSE 是否覆盖你的用途 | 阅读该 GitHub 仓库 LICENSE 与 README，记入本仓库 |
| Q4 | 官方 Qlib CN 数据包是否已恢复 | 每次 bootstrap 前查看 https://github.com/microsoft/qlib README |
| Q5 | 具体 ETF 子类型列表与 T+0 资格 | 以沪深交易所产品列表/公告为准，维护 `meta` 表，保守默认 T+1 |
| Q6 | 佣金是否「免五」、过户费精确口径 | 用你的券商账单校准 `fees.yaml` |

---

## 15. 参考链接

### 项目与框架

- Qlib：https://github.com/microsoft/qlib
- Qlib 初始化文档：https://qlib.readthedocs.io/en/stable/start/initialization.html
- Qlib 数据层：https://qlib.readthedocs.io/en/latest/component/data.html
- Qlib `config.py`（REG_CN）：https://github.com/microsoft/qlib/blob/main/qlib/config.py
- RD-Agent：https://github.com/microsoft/RD-Agent
- RD-Agent 安装与 LLM 配置：https://rdagent.readthedocs.io/en/stable/installation_and_configuration.html
- RD-Agent 金融场景：https://github.com/microsoft/RD-Agent/blob/main/docs/scens/quant_agent_fin.rst
- RD-Agent `.env.example`：https://github.com/microsoft/RD-Agent/blob/main/.env.example
- alphalens-reloaded：https://github.com/stefan-jansen/alphalens-reloaded
- 社区数据包示例：https://github.com/chenditc/investment_data

### 数据源条款入口

- Tushare Pro 文档：https://tushare.pro/document/1?doc_id=405
- Baostock：http://baostock.com/

### MiniMax

- 中国区 OpenAI SDK：https://platform.minimax.cn/docs/api-reference/text-openai-api
- 中国区 Chat Completions：https://platform.minimax.cn/docs/api-reference/text-chat-openai
- 国际区 OpenAI SDK：https://platform.minimax.io/docs/api-reference/text-openai-api
- 定价：https://platform.minimax.cn/docs/pricing/overview
- 速率限制：https://platform.minimax.cn/docs/guides/rate-limits
- 其它工具 Base URL：https://platform.minimax.cn/docs/m-plan/other-tools

### 交易规则（公开投资者教育 / 交易所）

- 上交所 ETF 问答（含 T+0 品种说明）：https://www.sse.com.cn/assortment/fund/etf/question/
- 交易规则以沪深北交易所最新《交易规则》文本为准；2026-07-06 实施的修订需单独核对（主板风险警示股涨跌幅、盘后固定价格、沪市基金收盘集合竞价等）

### 明确不纳入 v1

- ArcticDB：https://github.com/man-group/ArcticDB
- gs-quant：https://github.com/goldmansachs/gs-quant
- zipline：https://github.com/quantopian/zipline
- zipline-reloaded：https://github.com/stefan-jansen/zipline-reloaded

---

## 16. Cursor 实施时的硬性约束（Checklist）

1. 先做 Phase 1，合并后再开 Phase 2；不要一开头就装六库。
2. 任何 LLM 调用走 MiniMax；发现代码里出现 `api.openai.com` / `api.anthropic.com` 作为默认生产端点视为缺陷。
3. `LIVE_TRADING` 永假；不得实现券商下单适配器。
4. PaperBroker 单测红灯不得靠「放宽断言」绕过。
5. 文档与 YAML 中的费率/涨跌停必须带来源或核对日期注释。
6. 不修改用户的 Notion；本规格以本 Markdown 为唯一实现契约。
7. 美股/港股代码路径若因拷贝 Qlib 示例出现，删除或死代码隔离。
8. 提交前确保 `.env` 与数据大包不被 git 跟踪。

---

## 17. 最小日报模板（`daily_report.md`）

```markdown
# 纸面交易日报 {{ trade_date }}

- 账户: {{ account_id }}
- 初始资金: {{ init_cash }}
- 期末净值: {{ nav }}
- 现金: {{ cash }}
- 日收益: {{ day_ret }}
- 基准 {{ benchmark }} 日收益: {{ bench_ret }}（若可得）

## 成交
| 代码 | 方向 | 数量 | 价格 | 费用合计 |
| --- | --- | --- | --- | --- |
| ... | ... | ... | ... | ... |

## 拒单
| 代码 | 方向 | 原因码 | 说明 |
| --- | --- | --- | --- |
| ... | ... | ... | ... |

## 持仓 Top
| 代码 | 数量 | 可卖 | 成本 | 收盘价 |
| --- | --- | --- | --- | --- |
| ... | ... | ... | ... | ... |

## 声明
本报告来自研究用纸面模拟，不构成投资建议，不代表实盘可成交。
```

---

**文档结束。** 实现以本文件阶段门禁为准；与本文件冲突的「顺手优化」（引入被排除依赖、实盘接口、非 MiniMax LLM）一律不做。
