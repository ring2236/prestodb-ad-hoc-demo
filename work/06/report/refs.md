## 3.2 节参考文献与项目依据

［1］Sethi R, Traverso M, Sundstrom D, et al. [Presto: SQL on Everything](https://trino.io/Presto_SQL_on_Everything.pdf#page=3). ICDE, 2019, pp. 1802–1813. [DOI 10.1109/ICDE.2019.00196](https://doi.org/10.1109/ICDE.2019.00196)。第 III 节介绍架构。第 IV-C 节及其第 3 小节讨论优化、跨节点交换和数据布局，第 IV-D 节与图 4 说明哈希连接的建表和探测流水线。

［2］PrestoDB. [Cost based optimizations](https://prestodb.io/docs/current/optimizer/cost-based-optimizations.html#join-distribution-selection). 参见 Join Distribution Selection 和 Capping replicated table size。广播将完整建表输入复制给各参与节点，分区由各节点保存一部分。自动规划还可利用广播规模上限约束候选方案。

［3］PrestoDB. [Table Statistics](https://prestodb.io/docs/current/optimizer/statistics.html)、[Cost in EXPLAIN](https://prestodb.io/docs/current/optimizer/cost-in-explain.html) 和 [Release 0.274](https://prestodb.github.io/docs/current/release/release-0.274.html)。表统计由连接器提供。问号表示某项估计不可用，计划中的相对代价不能直接换算为秒或字节。版本说明记载了代价估计失败时考虑输入表规模的机制。在线文档会更新，本组实验版本固定为 PrestoDB 0.298.1。

［4］本组 [跨源订单 SQL](../../../demo/orders-by-group.sql) 与执行计划，基于仓库版本 [3ebca7e](https://github.com/ring2236/prestodb-ad-hoc-demo/tree/3ebca7ebee3654da4b5fa1e866d3f11232147030)。以下均为本组此前采集的记录。

| 核查内容 | 记录及位置 | 能从记录中读出的信息 |
| --- | --- | --- |
| 规划时的统计 | [统计记录](../../03/evidence/README.md)末段、[分布式计划](../../05/evidence/plan.txt)第 41–60 行 | 客户表行数未知。过滤后的订单估计为 8,164 行。 |
| 默认策略 | [默认运行计划](../../03/evidence/plan-analyze-default.txt)第 38–86 行 | Fragment 3 有 1 个任务。客户 3 行用于探测，订单 8,134 行用于建表。 |
| 固定广播 | [广播运行计划](../../03/evidence/plan-analyze-BROADCAST.txt)第 38–87 行 | Fragment 3 有 2 个任务，建表输入累计 6 行，源名单 3 行。订单用于探测。 |
| 固定分区 | [分区运行计划](../../05/evidence/partitioned-analyze.txt)第 52–92 行 | 两个上游片段都按连接键做哈希分区，建表输入共 3 行。三种计划在连接处均输出 32 行。 |

**规则的适用范围。** [03 的计划标注](../../03/plan-annotation.md)第 28–34 行记录了会话选项及对 [DetermineJoinDistributionType.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/iterative/rule/DetermineJoinDistributionType.java#L154-L185) 的解读。正文将默认计划解释为与已知规模回退规则相符。计划输出能直接确认建表方向，无法单独还原优化器比较候选方案的全过程。

**图和算例。** 图 3-2 是本节依据［1］和［2］绘制的双节点示意图，提供 [SVG 图源](join-strategies.svg) 和 [PNG 插图](join-strategies.png)。3.2.3 的通信量由文内假设推导，单位 MiB 表示 2²⁰ 字节。数值仅用于比较两种数据分发方式，未引用查询的全局交换量。
