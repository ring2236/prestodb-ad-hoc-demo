# 04 · Worker 执行与 Driver 源码

- **状态** 待校对（已按 01 在 `work/01/result-check.md` 中的跨段复核意见完成三项修订，待 01 终审合入）。
- **本次变化** 按 01 交叉复核意见修订三处细节：① 精确校正 PrestoDB `0.298.1` `LocalExecutionPlanner.java` 源码行号（`createLocalExchange` `L3288–L3371`：读取并发度 `L3301`、挂接写端 `L3348–L3353` 并单独注册 `DriverFactory` `L3354–L3360`、校验分区数 `L3367–L3368`、返回读端 `L3370`，并补齐 `L642–L655` 与 `L2525–L2550` 锚点）；② 在正文、讲稿与核对笔记中明确区分「`16` 个 Build Driver 实例」与「实际同时运行的线程数」，说明实例数由 `task.concurrency` 决定、实际并发运行线程由 `TaskExecutor` 按时间片调度，均值本身无法说明瞬时运行线程数；③ 统一均值近似写法（`8,134 ÷ 16 = 508.375 ≈ 508.38`，反推 `16 × 508.38 ≈ 8,134`），并统一采用「两路 Join 输入、三条 Pipeline」口径，同步微调两张 SVG 文案。
- **交付物路径** [逐页内容和讲稿](slides.md) · [Worker 执行层级对照图](worker-execution-hierarchy.svg) · [Fragment 3 算子流水线图](operator-pipeline.svg) · [Driver 0.298.1 源码核对笔记](driver-source-notes.md)。
- **验证或待验证** 已用 Python 1-based 行号逐行复核 PrestoDB `0.298.1` `LocalExecutionPlanner.java`、`TaskManagerConfig.java`、`Driver.java`、`Operator.java`、`Page.java` 全部引用行号；校验两张 SVG 的 XML 合法性及全宽渲染无重叠截断；校验 `work/04/*.md` 所有仓库相对路径链接有效。待验证：01 合入 PR #4、#6 后统一核对全组交叉引用及最终 PPT 合稿。
- **交给谁／需要谁** 请 01 复核上述三项修订后合入 PR #4 并同步 `agent.md`；03 同步更新 `plan-annotation.md` 的「两路输入、三条流水线」表述后两部分口径即完全一致；终稿合成后交 02 复核术语/口语解释、06 复核全文数字与图示。
