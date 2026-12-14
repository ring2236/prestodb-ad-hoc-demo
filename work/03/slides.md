# 03 · SQL 怎么变成计划（11:00–18:00）

接着 02 往下讲：两张表都找到了，它们在计划里怎么碰到一起。一共三页：SQL 先变成一棵计划树；分布式计划在哪几个地方切开；为什么计划长这样。计划都是在我们自己搭的集群上跑出来的，运行配置见 [evidence/README.md](evidence/README.md)，逐段标注和给 04、06 的说明见 [plan-annotation.md](plan-annotation.md)。

## 03-01 · SQL 先变成一棵计划树

**预计时间** 11:00–13:00（2 分钟）

**页面正文**

- Coordinator 收到 SQL 后：解析 → 分析（到 Catalog 查表、列、类型）→ 生成逻辑计划 → 优化 → 切成 Fragment。`EXPLAIN` 只输出计划，不真正执行。
- 执行顺序跟 SQL 的写法顺序不同。先 FROM / WHERE，然后 JOIN、GROUP BY，最后 ORDER BY 和输出。
- 真实计划里能看到优化器改了两处：日期过滤并进了订单扫描，成为一个 `ScanFilterProject` 节点；`count(*)` 拆成 `Aggregate(PARTIAL)` 和 `Aggregate(FINAL)`。

**图或证据** [sql-to-plan.png](sql-to-plan.png)（可编辑源文件 [sql-to-plan.drawio](sql-to-plan.drawio)）。右边的节点名取自 [plan-logical.txt](evidence/plan-logical.txt)，上方五步流程是示意。

**口语版** 相当于把问题拆成做题步骤：拿订单，去掉 1995 年以前的，给每张订单配上客户分组，按组数一下，排好序交上去。

**讲稿** 02 讲了数据从哪来，我接着讲 Coordinator 拿到这条 SQL 之后做了什么。第一步是解析，把文本变成语法树。然后去 Catalog 里查一下，这两张表在不在，`custkey`、`orderdate` 是什么类型。查完以后，SQL 就变成一棵算子树，也就是逻辑计划。大家看右边这棵树，从下往上就是执行顺序，跟左边 SQL 的写法正好反过来。SELECT 虽然写在第一行，其实是最后才输出。最先做的是扫描订单，同时把 1995 年以前的去掉。SQL 里 FROM 和 WHERE 是分开写的，计划里却只有一个节点 `ScanFilterProject`，因为优化器把过滤合进了扫描，每读出一批订单马上就筛。另一边扫描 PostgreSQL 里的客户分组。接下来按 `custkey` 做 Join，然后计数。计数被拆成了两段，为什么要拆，下一页能看出来。最后排序输出。现在这棵树还是按一台机器来画的，下一页看它是怎么切开、分到两个 Worker 上的。

**来源** [EXPLAIN 文档](https://prestodb.io/docs/0.298.1/sql/explain.html) · [Presto 原论文](https://trino.io/Presto_SQL_on_Everything.pdf) · [本组 SQL](../../demo/orders-by-group.sql) · [逻辑计划原始输出](evidence/plan-logical.txt)

## 03-02 · 分布式计划在哪里切成 Fragment

**预计时间** 13:00–16:00（3 分钟）

**页面正文**

- `EXPLAIN (TYPE DISTRIBUTED)` 输出了 5 个 Fragment。数据需要重新分发的地方会放一个 Exchange，计划就在那里切开，这条 SQL 一共有 4 处。
- 从下往上：Fragment 4 扫描、过滤订单（15,000 行剩 8,134 行）→ BROADCAST → Fragment 3 读客户分组，做 Join 和部分计数 → HASH(customer_group) → Fragment 2 最终计数 → ROUND_ROBIN → Fragment 1 排序 → SINGLE → Fragment 0 合并输出。
- Fragment 后面方括号里写的是它的 Task 怎么分布。`[tpch:orders:15000]` 按 TPC-H 连接器的分区，跑了 2 个 Task；`[SOURCE]` 按 Split 分，PostgreSQL 只给了 1 个 Split，所以只有 1 个 Task；`[HASH]` 按分组键分。`Output partitioning` 是这个 Fragment 的输出怎么发给上一层。
- Join 出来 32 行，在本地先数成 2 行再发出去，所以网络上只传 2 行。

**图或证据** [plan-annotated.png](plan-annotated.png)（可编辑源文件 [plan-annotated.drawio](plan-annotated.drawio)）。Fragment 编号、节点名、分区方式按 [plan-distributed.txt](evidence/plan-distributed.txt) 原样标出，行数和 Task 数取自同一环境的 [plan-analyze-default.txt](evidence/plan-analyze-default.txt)。现场可以跑 `bash demo/run.sh plan` 对照原文。

**口语版** 整个流程分给五个小组，每组只管自己那几步。东西要从一组交到下一组的地方，就是计划切开的地方。

**讲稿** 这是同一条 SQL 在两个 Worker 的集群上跑出来的分布式计划，从下往上看。最下面是 Fragment 4，有 2 个 Task，各自生成一部分订单，生成完马上按日期筛，15,000 行剩下 8,134 行，而且只留了 `custkey` 这一列。往上第一个红箭头标的是 BROADCAST，意思是这 8,134 行订单要完整复制一份，发给上面每个 Task。Fragment 3 只有 1 个 Task，因为 PostgreSQL 那张表只切出 1 个 Split。它读到 3 个客户，跟订单按 `custkey` 匹配，得到 32 条，就是零售 11 条加企业 21 条。匹配完在本地先做一次计数，32 行变 2 行。第二个箭头按 `customer_group` 做哈希，同一个组的计数会发到同一个 Task 上，Fragment 2 在那里把它们加起来。再往上两个箭头负责排序和汇总，最后 Fragment 0 把有序的结果交给客户端。图上每个红箭头的地方，数据都要在节点之间传一次。06 后面比较两种 Join，比的就是最下面这个箭头。

**来源** [EXPLAIN 文档](https://prestodb.io/docs/0.298.1/sql/explain.html) · [Presto 概念：Stage、Exchange](https://prestodb.io/docs/0.298.1/overview/concepts.html) · [分布式计划原始输出](evidence/plan-distributed.txt) · [EXPLAIN ANALYZE 原始输出](evidence/plan-analyze-default.txt) · [TpchPartitioningHandle 源码](https://github.com/prestodb/presto/blob/0.298.1/presto-tpch/src/main/java/com/facebook/presto/tpch/TpchPartitioningHandle.java)

## 03-03 · 为什么广播的是订单，然后交给 04

**预计时间** 16:00–18:00（2 分钟，含交接）

**页面正文**

- 默认计划复制的是 8,134 行订单，3 行的客户表反而没被复制。原因是 PostgreSQL 这张表没有统计信息：`SHOW STATS FOR pg.public.customer_groups` 全是空值。TPC-H 订单有统计，过滤后估计 8,164 行、143.51 kB，实际是 8,134 行。
- 默认的 `join_distribution_type=AUTOMATIC` 本来按代价选方案，有估不出来的项时，改为按表大小判断（`size_based_join_distribution_type=true`）。客户表大小不知道，订单这边知道而且不大，所以优化器把两边对调，订单成了被复制的 build 侧。
- 结果是 Join 全在 1 个 Task 里做，订单都要通过网络送到这一个地方。如果设成 `BROADCAST`，被复制的会换成客户表，Join 在 2 个 Task 里做（[实测输出](evidence/plan-analyze-BROADCAST.txt)）。设成 `PARTITIONED`，两边都按 `custkey` 重新分区，计划会多一个 Fragment。这三份计划都交给 06 做对比。

**图或证据** 三份计划并排：默认计划 Fragment 4 的 `Output partitioning: BROADCAST`；[BROADCAST 计划](evidence/plan-distributed-BROADCAST.txt) Fragment 4 `[SOURCE]` 的 `BROADCAST`；[PARTITIONED 计划](evidence/plan-distributed-PARTITIONED.txt) Fragment 4、5 的 `HASH [custkey]`。判断逻辑在 [DetermineJoinDistributionType.java 第 154–185 行](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/iterative/rule/DetermineJoinDistributionType.java#L154-L185)。

**口语版** 分活的人不知道客户名单有多长，只知道筛完的订单大概八千条，就把订单拿去复印了。其实名单只有三行，他看不到这个信息。

**讲稿** 刚才最下面那个箭头，可能有同学注意到了，复制的是 8,134 行订单，不是那 3 行客户。原因是优化器缺信息。对两张表分别跑 SHOW STATS，TPC-H 能报出 15,000 行，PostgreSQL 这张表什么也报不出来。默认的 AUTOMATIC 会先算几种方案的代价，有估不出来的就改成看大小：哪边能确定比较小，就复制哪边。订单能估出来大概八千行，客户表估不出来，所以复制了订单。这样一来，整个 Join 都在 1 个 Task 里做。如果手动设成 BROADCAST，复制的就变成客户表；设成 PARTITIONED，两边都按客户编号分散。几种设置的具体差别 06 会实测给大家看。下面请 04 接着讲 Fragment 3。它只有 1 个 Task，但里面有两路输入，还有 Join 和部分聚合，04 会讲数据在这个 Task 里是怎么一批一批往下传的。

**来源** [Join 分布策略属性](https://prestodb.io/docs/0.298.1/admin/properties.html#join-distribution-type) · [DetermineJoinDistributionType 源码](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/iterative/rule/DetermineJoinDistributionType.java) · [三份计划与统计采集](evidence/README.md)
