# RD-Agent 产出如何并回本仓库

**RD-Agent 不替代 `daily-run` / PaperBroker。** 它只做因子/模型研发；日频纸面循环仍走 `python -m app.main daily-run`。

## 推荐合并路径

0. **轻量探针（已可跑，控费）**：
   ```bash
   source .venv/bin/activate
   export PYTHONPATH="$PWD/src"
   python scripts/phase3_minimax_factor_probe.py
   # → data/rdagent/out/factor_probe_latest.json
   ```
1. 完整 RD-Agent 短循环（需镜像构建成功；当前环境 PyPI/SSL 不稳定时可能失败）：
   ```bash
   rdagent fin_factor   # 优先：因子短轮，控费
   # 或 rdagent fin_quant  # 因子+模型，轮次务必裁短
   ```
2. 导出产物（因子表达式 / parquet / 模型配置）到挂载卷，例如：
   - `/data/rdagent/out/factors/*.py` 或表达式列表
   - `/data/rdagent/out/pred_*.parquet`
3. 人工审阅后拷贝到本仓库：
   - 因子代码 → `src/app/research/factors/`（可新建）或自定义 Qlib handler 配置
   - 预测帧 → `data/models/pred_latest.parquet`（列：`datetime,instrument,score`）
   - 工作流调参 → `configs/qlib/` 新 YAML（勿覆盖未审阅的生产 workflow）
4. 用 Phase 1 `qrun` 或 Phase 2 `daily-run` 验证；PaperBroker 规则不变。

## 禁止

- 把 RD-Agent Qlib Docker 沙箱当成本系统 scheduler
- 在 RD-Agent `.env` 写入 `api.openai.com` / `api.anthropic.com` 作为默认 Chat 端点
- 无预算告警的长跑 `fin_quant`
