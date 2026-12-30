# 04 · Worker 执行与 Driver 源码（含报告第 4 章）

- **状态** 已交付报告第 4 章正文与通用原理图，待 01 统稿复核；PPT 阶段素材（PR #4）已合入 `main`。
- **本次变化** 按 `PrestoDB小组报告分工与实验设计.md` 撰写第 4 章「任务调度与流水线执行」（`work/04/report/chapter.md`），覆盖 Plan Fragment → Stage → Task → Driver/Operator 逐页处理（`Page`）、`needsInput()` 与输出缓冲背压及非阻塞线程让出、内存紧张时的本地磁盘溢写（Spill），以及根 Stage 汇总后经 HTTP 流式返回客户端；另绘制去业务化的通用 Worker 内部流水线图（`worker-pipeline.svg` 及 2× 高清 `worker-pipeline.png`），清晰标出 `Page` 传递方向、下游暂停接收时的阻塞位置与磁盘溢写路径。
- **交付物路径**
  - 报告第 4 章：[第 4 章正文](report/chapter.md) · [Worker 内部流水线图 SVG](report/worker-pipeline.svg) · [高清 PNG](report/worker-pipeline.png)
  - 原 PPT 阶段交付（已合入 `main`）：[逐页内容和讲稿](slides.md) · [Worker 执行层级对照图](worker-execution-hierarchy.svg) · [Fragment 3 算子流水线图](operator-pipeline.svg) · [Driver 0.298.1 源码核对笔记](driver-source-notes.md)
- **验证或待验证** 已核对报告正文约 530 字（纯中文 497 字，符合 450–600 字要求）、全部引用链接均指向 Presto 原论文及 PrestoDB `0.298.1` 精确源码行号（`Driver.java L310–L583`、`PartitionedOutputBuffer.java L162`、`HashAggregationOperator.java L434`）；已校验 `worker-pipeline.svg` 的 XML 合法性并高分辨率渲染检查 `worker-pipeline.png` 确认无重叠截断、无具体业务标注。
- **交给谁／需要谁** 请 01（安嘉祺）审阅合入并在全组统稿时直接引用 `work/04/report/chapter.md` 与 `work/04/report/worker-pipeline.png`（同时建议先合入修正署名错位的 PR #10）。
