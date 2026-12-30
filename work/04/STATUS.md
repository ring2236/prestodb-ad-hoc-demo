# 04 · Worker 执行与 Driver 源码（含报告第 4 章）

- **状态** 已交付报告第 4 章完整扩写版正文与通用原理图，待 01 统稿复核；PPT 阶段素材（PR #4）已合入 `main`。
- **本次变化** 按最新不限字数要求将第 4 章「任务调度与流水线执行」（`work/04/report/chapter.md`）扩充为 4.1–4.4 四个完整小节（纯中文约 2,100 字）：① `4.1` 系统阐述 `Plan Fragment → Stage → Task → Pipeline / Driver` 两级并行与 `TaskExecutor` 1 秒时间片（`SPLIT_RUN_QUANTA`）多级反馈队列调度，区分逻辑 Driver 实例数与物理线程数；② `4.2` 详述列式 `Page`（`Block[]` + `positionCount`）批处理优势与 `Driver.processInternal()` 逐页交接、结束传播与逆序算子回收流程；③ `4.3` 深入拆解算子级 `needsInput()` 与跨 Stage `OutputBuffer.isFull()` 背压传导、异步 Future 非阻塞让出线程，以及内存紧张时有状态算子（`HashAggregationOperator`、`HashBuilderOperator`）的本地磁盘溢写（Spill to Disk）与性能权衡；④ `4.4` 交代根 Stage 汇总与客户端 HTTP 分页游标流式拉取机制，并自然衔接第 5 章的长尾任务与 MPP 扩容分析。配图沿用去业务化的 `worker-pipeline.svg` / 2× 高清 `worker-pipeline.png`。
- **交付物路径**
  - 报告第 4 章：[第 4 章正文](report/chapter.md) · [Worker 内部流水线图 SVG](report/worker-pipeline.svg) · [高清 PNG](report/worker-pipeline.png)
  - 原 PPT 阶段交付（已合入 `main`）：[逐页内容和讲稿](slides.md) · [Worker 执行层级对照图](worker-execution-hierarchy.svg) · [Fragment 3 算子流水线图](operator-pipeline.svg) · [Driver 0.298.1 源码核对笔记](driver-source-notes.md)
- **验证或待验证** 已核对 9 条参考文献全部与正文角标 `[1]`–`[9]` 一一对应，并均在 Presto 原论文及 PrestoDB `0.298.1` 源码逐行验证（`LocalExecutionPlanner.java L3288–L3371`、`TaskManagerConfig.java L79`、`PrioritizedSplitRunner.java L43–L165`、`Page.java L45–L110`、`Driver.java L310–L583`、`PartitionedOutputBuffer.java L162`、`HashAggregationOperator.java L434`、`HashBuilderOperator.java L388`）；配图已高分辨率渲染目视确认无重叠截断、无具体业务标注。
- **交给谁／需要谁** 请 01（安嘉祺）审阅合入 PR #11 并在全组统稿时采用 `work/04/report/chapter.md` 与 `work/04/report/worker-pipeline.png`（同时建议先合入修正署名错位的 PR #10）。
