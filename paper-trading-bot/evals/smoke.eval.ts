import { defineEval } from "@grok/agent-sdk/evals";

export default defineEval({
  tags: ["smoke"],
  description: "Calls paper_status for readiness JSON.",
  async test(t) {
    await t.send("用 paper_status 看一下纸面交易项目是否就绪。");
    t.succeeded();
    t.calledTool("paper_status");
  },
});
