# 05 · 跨源查询实跑与演示

- **状态** 待校对。`wg` 上的 1 个 Coordinator、2 个 Worker 和 PostgreSQL 已完成验证。
- **本次变化** 更新读表、结果、计划和离线回放图。三轮 Join 对照按同一次查询保留耗时和两侧算子的输入。修正后的 `compare` 已复跑通过。
- **交付物** [实验记录与交接](evidence/README.md)、[逐页讲稿](slides.md)、[上台操作与切图顺序](demo.md)、[采集脚本](capture.py)。
- **验证** 01 的复核脚本通过，零售 11 单、企业 21 单。两个策略各运行三次，每次两个 Worker 均完成了任务。六次 SELECT 对应 [12 条 Join 输入记录](evidence/join-inputs.tsv)，两份 `EXPLAIN ANALYZE` 对应两种分布标签。
- **交接** 01 用 `check.tsv` 和 `query.tsv` 复核终稿。02 使用两表读取证据。03 和 04 对照默认计划的 Fragment 3、4。06 按 `queryId` 对照查询耗时和两侧输入，用固定策略的两份运行计划核对远程输入的来源。
