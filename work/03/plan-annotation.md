# 03 · 分布式计划标注和交接说明

这里把 03 讲的那份计划按 Fragment 拆开标注，04、05、06 需要时可以直接引用。计划原文在 [plan-distributed.txt](evidence/plan-distributed.txt)，行数和 Task 数在 [plan-analyze-default.txt](evidence/plan-analyze-default.txt)，运行配置在 [evidence/README.md](evidence/README.md)。PlanNodeId 每次跑都可能变，引用时写「Fragment 号 + 节点名」就好。

## 5 个 Fragment，4 处切分

| Fragment | 分布方式 | Task 数（实测） | 包含的节点 | 输出给上一层 | 说明 |
| --- | --- | ---: | --- | --- | --- |
| 4 | `[tpch:orders:15000]` | 2 | `ScanFilterProject`：扫描 orders，过滤 `orderdate >= DATE '1995-01-01'`，只输出 `custkey` 和哈希值 | BROADCAST | 15,000 行过滤后剩 8,134 行（过滤掉 45.77%） |
| 3 | `[SOURCE]` | 1 | `ScanProject`（pg 客户分组）、`RemoteSource[4]` → `LocalExchange HASH(custkey)`、`InnerJoin`（REPLICATED）、`Project`、`Aggregate(PARTIAL)` | HASH [customer_group] | probe 3 行，build 8,134 行，Join 输出 32 行，部分计数后 2 行 |
| 2 | `[HASH]` | 2 | `RemoteSource[3]` → `LocalExchange HASH(customer_group)` → `Aggregate(FINAL)` → `Project` | ROUND_ROBIN | 同一组的部分计数在同一个 Task 里相加 |
| 1 | `[ROUND_ROBIN]` | 2 | `RemoteSource[2]` → `PartialSort` → `LocalMerge` | SINGLE（有序） | 各 Task 先在本地排序 |
| 0 | `[SINGLE]` | ANALYZE 输出里没有这一段 | `RemoteMerge[1]` → `Output` | 客户端 | 归并成一份有序结果，列名改成 `order_count` |

怎么找切分点：上层 Fragment 里的 `RemoteSource[n]` 接的是 Fragment n 的输出（看 Fragment n 的 `Output partitioning`）。每一对就是一次 Exchange。

## 扫描、过滤、Join、聚合分别在哪

| 操作 | 计划里的节点 | 所在 Fragment |
| --- | --- | --- |
| 扫描 | `ScanFilterProject`（tpch.orders）、`ScanProject`（pg.customer_groups） | 4、3 |
| 过滤 | `filterPredicate = (orderdate) >= (DATE'1995-01-01')`，在订单扫描节点里 | 4 |
| Join | `InnerJoin [("custkey_0" = "custkey")]`，`Distribution: REPLICATED` | 3 |
| 聚合 | `Aggregate(PARTIAL)` → HASH 交换 → `Aggregate(FINAL)` | 3 → 2 |

PostgreSQL 扫描的 `layout` 是 `domains=ALL`。SQL 里没有对客户表加条件，所以也没有条件下推到 PostgreSQL。

## 默认计划为什么广播订单

1. `SHOW STATS FOR pg.public.customer_groups` 各列都是空的，TPC-H 订单表有 15,000 行的统计。计划里 pg 扫描的估计值是 `rows: ? (?)`，订单过滤后估计 `rows: 8,164 (143.51kB)`。
2. 相关会话参数（`SHOW SESSION` 查到的默认值）：`join_distribution_type=AUTOMATIC`，`size_based_join_distribution_type=true`，`use_broadcast_when_buildsize_small_probeside_unknown=false`，`confidence_based_broadcast_enabled=false`。
3. 源码 [DetermineJoinDistributionType.java L154–L185](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/iterative/rule/DetermineJoinDistributionType.java#L154-L185)：候选方案的代价里有未知项时，走 `getSizeBasedJoin`。右边的客户表大小未知，算不上「低于广播上限」；左边的订单能估出来，符合条件，于是 `flipChildren()` 对调两边，再设成 `REPLICATED`。计划里 Join 条件写成 `custkey_0 = custkey`，客户表的列在左边，和对调的结果对得上。

所以默认计划里，被复制、用来建哈希表的 build 侧是订单，probe 侧是 3 行客户。这只是统计缺失导致的结果，不能说明广播大的一边更好。

## 三种设置下的计划

| 设置 | Join 所在 Fragment | 复制或重分区的是谁 | Fragment 数 | 证据 |
| --- | --- | --- | ---: | --- |
| AUTOMATIC（默认） | 3 `[SOURCE]`，1 个 Task | 订单 BROADCAST | 5 | [计划](evidence/plan-distributed.txt) · [ANALYZE](evidence/plan-analyze-default.txt) |
| BROADCAST | 3 `[tpch:orders:15000]`，2 个 Task | 客户表 BROADCAST（build 共 6 行，3 行 × 2 个 Task） | 5 | [计划](evidence/plan-distributed-BROADCAST.txt) · [ANALYZE](evidence/plan-analyze-BROADCAST.txt) |
| PARTITIONED | 3 `[HASH]` | 订单和客户表都按 `HASH [custkey]` 重分区 | 6 | [计划](evidence/plan-distributed-PARTITIONED.txt) |

Join 之后的部分三种设置都一样：部分聚合 → HASH(customer_group) → 最终聚合 → 排序 → 输出。

## 给 04

- 建议讲 Fragment 3。它只有 1 个 Task，但有两路 Join 输入、InnerJoin 和部分聚合，讲 Driver 和 Operator 之间怎么传 Page 比较合适。如果还想讲一个 Stage 里有多个 Task，可以拿 Fragment 4 举例（2 个 Task，每个约 7,500 行）。
- 按 04 核对 PrestoDB 0.298.1 源码后的结论，Fragment 3 是**两路 Join 输入、三条流水线（Pipeline）**，因为 `LocalExchange` 把 build 侧拆成了写端和读端两条独立流水线：
  1. 接收订单：`RemoteSource[4] → LocalExchangeSink`
  2. 构建哈希表：`LocalExchangeSource → HashBuilder`（按默认并发度 16 建了 16 个 Build Driver 实例，8,134 ÷ 16 = 508.375，和 ANALYZE 里的 `avg. 508.38 rows` 吻合；这里指 Driver 实例数，不代表同时运行的线程数）
  3. 匹配与聚合：`ScanProject → LookupJoin → Project → Aggregate(PARTIAL) → PartitionedOutput`
- 我讲完的最后一句是：「下面请 04 接着讲 Fragment 3。」

## 给 06

- 06 原来打算用「把客户名单复制给每个人」来讲 BROADCAST，这对应的是手动设置 `BROADCAST` 后的计划。默认 AUTOMATIC 复制的是订单。对比时最好写清楚用的是哪个会话设置，原因可以引用上面那一节。
- 手动 BROADCAST 时，Fragment 3 输出了 31 行部分计数，默认计划只有 2 行。我猜是因为 probe 侧分散在多个 Driver 上，每个 Driver 各自输出部分结果，这一点没有核实。这个差别可以在对照表里注明，但不要拿来说明哪种策略更好。
- 上面的 ANALYZE 都只跑了一次，没有预热，耗时没有参考价值。耗时对比以 06 多跑几轮的结果为准。

## 给 05

已将 03 的 `evidence/plan-distributed.txt` 与 05 发布的 `work/05/evidence/plan.txt` 逐行比对，去除 CSV 引号和每次运行变化的 `PlanNodeId` 后全文一致，Fragment 划分、`Distribution` 和 `Output partitioning` 完全相同，图和标注不需要改。
