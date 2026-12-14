# 03 · SQL 怎么变成计划

- **状态** 已复核，待合入。三页内容、讲稿和两张图已完成，已按 04 源码核实更新流水线交接，并已与 05 正式计划比对一致。
- **本次变化** 按 04 源码核实和 01 复核意见更新了 [plan-annotation.md](plan-annotation.md)：将默认计划 Fragment 3 的交接描述从「推测两条流水线」修正为「两路 Join 输入、三条流水线（`LocalExchange` 将 build 侧拆为写端与读端两条流水线，加 probe 主线）」，并补充了与 05 正式计划的比对结果。核对了 `slides.md` 和两张图，均只写「两路输入」，与三条流水线不冲突。
- **交付物路径** [逐页内容和讲稿](slides.md) · 计划图 [PNG](plan-annotated.png) / [drawio](plan-annotated.drawio) · SQL 到计划 [PNG](sql-to-plan.png) / [drawio](sql-to-plan.drawio) · [标注和交接说明](plan-annotation.md) · [原始输出和命令](evidence/README.md)
- **验证或待验证** 已核对：`bash demo/run.sh plan` 连跑 3 次结构一致；查询结果 `enterprise 21`、`retail 11` 与 01 一致；图上的行数、Task 数与 ANALYZE 输出一致；默认计划已与 05 的 `work/05/evidence/plan.txt` 逐行比对一致（仅内部 PlanNodeId 随运行变化）；Fragment 3 的流水线划分已与 04 的源码核对对齐。
- **交给谁／需要谁** 01 复核本次交接修订后可合入 PR #6，合稿时用两张 PNG，要改图可以用 diagrams.net 打开 `.drawio`。04 接 Fragment 3（两路 Join 输入、三条流水线，见 [plan-annotation.md](plan-annotation.md#给-04)）。06 注意默认计划复制的是订单，「复制客户名单」是手动设成 BROADCAST 之后的情况。
