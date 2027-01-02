# 03 · SQL 怎么变成计划

## 期末报告 · 03 王嘉楠

- **状态**　已交付，供 01 合稿。
- **本次变化**　完成第 3 章 3.1 节《从 SQL 到分布式执行计划》，解释语义分析、逻辑优化、局部聚合、按键重分区与片段划分。署名按分工更正 PR #10。
- **交付物**　[正文](report/chapter.md) · [Word](report/王嘉楠-3.1-正文.docx) · [PDF](report/王嘉楠-3.1-正文.pdf) · [原理批注版](report/王嘉楠-3.1-原理批注版.docx) · [合稿短版](report/王嘉楠-3.1-合稿短版.docx) · [图 3-1](report/aggregation.svg) · [答辩提示](report/notes.md) · [参考资料](report/refs.md)。
- **验证**　[查询 B 的实测与复现方法](report/query-b/README.md)。双 Worker 下，重分区接收量从 8,166,238 行、195,989,712 B 变为 12 行、636 B，三组订单的笔数和金额逐项一致。运行 `python3 work/03/report/query-b/verify.py` 可离线核验。
- **交接**　01 可按篇幅选用正文或[短版](report/short.md)，图 3-1 与 06 的图 3-2 连续编号。表 3-1 仅比较同一处交换的接收量，和第 5 章扩容计时分开。3.1 末段衔接 06 的分布式 Join。

## 课堂汇报材料（原记录）


- **状态** 已复核，待合入。三页内容、讲稿和两张图已完成，已按 04 源码核实更新流水线交接，并已与 05 正式计划比对一致。
- **本次变化** 按 04 源码核实和 01 复核意见更新了 [plan-annotation.md](plan-annotation.md)：将默认计划 Fragment 3 的交接描述从「推测两条流水线」修正为「两路 Join 输入、三条流水线（`LocalExchange` 将 build 侧拆为写端与读端两条流水线，加 probe 主线）」，并补充了与 05 正式计划的比对结果。核对了 `slides.md` 和两张图，均只写「两路输入」，与三条流水线不冲突。
- **交付物路径** [逐页内容和讲稿](slides.md) · 计划图 [PNG](plan-annotated.png) / [drawio](plan-annotated.drawio) · SQL 到计划 [PNG](sql-to-plan.png) / [drawio](sql-to-plan.drawio) · [标注和交接说明](plan-annotation.md) · [原始输出和命令](evidence/README.md)
- **验证或待验证** 已核对：`bash demo/run.sh plan` 连跑 3 次结构一致；查询结果 `enterprise 21`、`retail 11` 与 01 一致；图上的行数、Task 数与 ANALYZE 输出一致；默认计划已与 05 的 `work/05/evidence/plan.txt` 逐行比对一致（仅内部 PlanNodeId 随运行变化）；Fragment 3 的流水线划分已与 04 的源码核对对齐。
- **交给谁／需要谁** 01 复核本次交接修订后可合入 PR #6，合稿时用两张 PNG，要改图可以用 diagrams.net 打开 `.drawio`。04 接 Fragment 3（两路 Join 输入、三条流水线，见 [plan-annotation.md](plan-annotation.md#给-04)）。06 注意默认计划复制的是订单，「复制客户名单」是手动设成 BROADCAST 之后的情况。
