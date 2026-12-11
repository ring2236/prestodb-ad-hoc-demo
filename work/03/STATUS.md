# 03 · SQL 怎么变成计划

- **状态** 待校对。三页内容、讲稿和两张图已经做完，等 05 发布正式结果后再核对一遍，也等 04、06 确认交接。
- **本次变化** 用仓库里的配置在本机 Docker 起了 1 个 Coordinator 和 2 个 Worker（0.298.1-9e1b45f）。跑了默认、BROADCAST、PARTITIONED 三种设置下的分布式计划，还有逻辑计划和两次 EXPLAIN ANALYZE。图里标出了 5 个 Fragment、4 处 Exchange，以及扫描、过滤、Join、聚合各在哪里。另外发现默认计划广播的是订单，不是客户表，用 `SHOW STATS` 和优化器源码查到了原因。
- **交付物路径** [逐页内容和讲稿](slides.md) · 计划图 [PNG](plan-annotated.png) / [drawio](plan-annotated.drawio) · SQL 到计划 [PNG](sql-to-plan.png) / [drawio](sql-to-plan.drawio) · [标注和交接说明](plan-annotation.md) · [原始输出和命令](evidence/README.md)
- **验证或待验证** 已核对：`bash demo/run.sh plan` 连跑 3 次，计划结构一样；查询结果 `enterprise 21`、`retail 11`，和 01 一致；图上的行数、Task 数和 ANALYZE 输出一致。还没核对：05 正式环境下的计划是否相同（我这边只把宿主机端口改成了 18080，容器里的配置没动）；04 那边需要用源码确认流水线的推测。
- **交给谁／需要谁** 04 接 Fragment 3，见 [plan-annotation.md](plan-annotation.md#给-04)。06 注意默认计划复制的是订单，「复制客户名单」是手动设成 BROADCAST 之后的情况。05 发布 `work/05/evidence/` 后告诉我一声。01 合稿时用两张 PNG 就行，要改图可以用 diagrams.net 打开 .drawio 文件。
