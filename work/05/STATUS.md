# 05 · 实验与报告

## 小组报告补充实验 · MPP 并行聚合

- **状态** 第 5 章已扩写至约 1,000 字，补充分批调度、各阶段实际并行度和扫描负载不均的分析。沿用原有三档数据规模与四档 Worker 配置。
- **交付** [第 5 章合稿正文](report/chapter.md) · [实测图](evidence/mpp/results/main/mpp.png) · [实验方法与复现](evidence/mpp/README.md)
- **验证** 24 次预热和 60 次正式查询均核对通过。单机 Docker 下，1.5 亿行的耗时中位数从 35.58 秒降至 11.49 秒。8 个 Worker 为同日晚间补测。
- **交接** 01 合稿时可直接使用合稿正文与主图。仓库中对应的目录为 `work/05/evidence/mpp/`。

## 原课堂汇报 · 跨源查询实跑与演示

- **状态** 待校对。`wg` 上的 1 个 Coordinator、2 个 Worker 和 PostgreSQL 已完成验证。
- **本次变化** 更新读表、结果、计划和离线回放图。三轮 Join 对照按同一次查询保留耗时和两侧算子的输入。修正后的 `compare` 已复跑通过。
- **交付物** [实验记录与交接](evidence/README.md)、[逐页讲稿](slides.md)、[上台操作与切图顺序](demo.md)、[采集脚本](capture.py)。
- **验证** 01 的复核脚本通过，零售 11 单、企业 21 单。两个策略各运行三次，每次两个 Worker 均完成了任务。六次 SELECT 对应 [12 条 Join 输入记录](evidence/join-inputs.tsv)，两份 `EXPLAIN ANALYZE` 对应两种分布标签。
- **交接** 01 用 `check.tsv` 和 `query.tsv` 复核终稿。02 使用两表读取证据。03 和 04 对照默认计划的 Fragment 3、4。06 按 `queryId` 对照查询耗时和两侧输入，用固定策略的两份运行计划核对远程输入的来源。
