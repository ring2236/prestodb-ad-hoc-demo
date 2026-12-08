# 04 · Worker 执行与 Driver 源码

- **状态** 待依赖（已完成 0.298.1 源码核对、两张示意图和三页逐页素材，待 03 标注真实 Fragment 编号与算子名后回填对齐）。
- **本次变化** 逐行核对 PrestoDB `0.298.1` 的 `Driver.java`、`Operator.java` 和 `Page.java`，绘制 Worker 执行层级图与单条 Driver 算子流水线图，补齐 18:00–26:00 的三页正文、口语版和讲稿（`04-01` 至 `04-03`），并列出待 03/05 对齐的占位清单。
- **交付物路径** [逐页内容和讲稿](slides.md) · [执行层级示意图](worker-execution-hierarchy.svg) · [算子流水线示意图](operator-pipeline.svg) · [Driver 0.298.1 源码核对笔记](driver-source-notes.md)。
- **验证或待验证** 已核对 PrestoDB `0.298.1` 官方 GitHub 源码文件、精确行号（`Driver.java` `L310–L345`、`L436–L474`、`L477–L534`，`Operator.java`、`Page.java`）及 6 个相关 Operator 类名存在性，并渲染检查了两张 SVG 排版无遮挡。额外发现 `README.md` 中 `Driver.java` 链接使用了旧模块路径 `presto-main`（在 `0.298.1` 为 404，实际位于 `presto-main-base`），已在本段交付物中采用可达路径并提示 01 评估同步。本段尚未填入真实 Fragment 编号及实测计划中的精确算子顺序，待 05 发布实测计划、03 完成计划标注后补齐复核。
- **交给谁／需要谁** 请 01 先行评审合入本段并行素材（并可视情况同步修正 `README.md` 中的 `Driver.java` 链接）；需要 05 发布真实 `EXPLAIN (TYPE DISTRIBUTED)` 与 `EXPLAIN ANALYZE` 输出、03 标出供 04 接续的 Fragment 编号与算子列表，届时 04 按 [对齐清单](driver-source-notes.md#5-待-03--05-交付后的对齐清单) 回填；终稿合成后交 02 复核口语表述、06 核对数据与图示。
