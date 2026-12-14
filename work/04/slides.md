# 04 · Worker 执行与 Driver 源码（18:00–26:00）

接 03 结尾：「下面请 04 接着讲 Fragment 3。」三页沿着默认计划（`join_distribution_type = AUTOMATIC`）的 Fragment 4 与 Fragment 3，依次拆解「Stage / Task / Driver 执行层级 → Fragment 3 内部三条 Pipeline 与列式 Page → `Driver.java` 交接源码」。计划结构对照 05 的 `work/05/evidence/plan.txt` 与 03 的 `work/03/plan-annotation.md`，默认计划运行行数与 Task 数对照 `work/03/evidence/plan-analyze-default.txt`，源码固定核对 PrestoDB `0.298.1`。

## 04-01 · 从 Fragment 到 Worker：Stage、Task 与 Driver 的层级映射

**预计时间** 18:00–20:30（2.5 分钟）

**页面正文**

- **Stage 与 Task（节点级并行）**：Stage 是 Coordinator 对应单个 Plan Fragment 维护的逻辑调度单元，不在 Worker 直接运行；Task 是 Stage 在具体 Worker 节点上的执行实例。
  - **多 Task 对照（Fragment 4 `[tpch:orders:15000]`）**：在 2 个 Worker 上实例化为 2 个 Task（每 Task 输入约 7,500 行，合计 15,000 行，经 `orderdate >= DATE '1995-01-01'` 过滤 45.77% 后输出 8,134 行、142.98 kB，`BROADCAST` 发往 Fragment 3）。
  - **单 Task 对照（Fragment 3 `[SOURCE]`）**：`pg.public.customer_groups` 仅切分出 1 个 Split，故只实例化为 1 个 Task，但内部仍存在并发。
- **Pipeline 与 Driver（任务内并行）**：单个 Task 内由 `LocalExecutionPlanner` 编译出多条 Pipeline；每条 Pipeline 实例化为一个或多个 **Driver 实例**（内存中串联的一组 Operator，最小调度单元）。
- **Fragment 3 实例数与线程数区分**：`LocalExchange[HASH][$hashvalue_14]` 在 `LocalExecutionPlanner.createLocalExchange`（`L3301` 读取并发度、`L3367` 校验分区数）按默认 `task.concurrency = 16`（`TaskManagerConfig.java L79`）创建 **16 个 Build Driver 实例**。按 16 个实例折算，`8,134 ÷ 16 = 508.375 ≈ 508.38`（四舍五入保留两位小数），与 `EXPLAIN ANALYZE` 的 `avg.: 508.38 rows` 吻合。需区分：**16 是 Driver 实例数，不等同于同一时刻同时运行的线程数**——实际并发运行线程数由 Worker 的 `TaskExecutor` 线程池按时间片协作调度决定；Probe 侧仅 1 个 PostgreSQL Split，对应 **1 个 Driver 实例**。

**图或证据** [Worker 执行层级对照图](worker-execution-hierarchy.svg)（对照 `work/05/evidence/plan.txt` 与 `work/03/evidence/plan-analyze-default.txt`；1 Coordinator + 2 Worker，PrestoDB `0.298.1-9e1b45f`）。

**口语版** Stage 是总分工，Task 落到各台 Worker，Driver 是单个 Task 里按分区建出的多条算子流水线实例。

**讲稿** 承接 03 刚才的结尾，我们直接进到默认计划的 Fragment 3，看它在 Worker 节点上是怎么真正跑起来的。先用左边的 Fragment 4 和右边的 Fragment 3 对照，把 Stage、Task、Driver 这三个层级区分开。Stage 是 Coordinator 用来建模一个 Plan Fragment 的逻辑阶段，本身不在 Worker 上运行；真正落到机器上的是 Task。看左边 Fragment 4，TPC-H 订单表有多个 Split，所以 Stage 4 在两台 Worker 上各起了一个 Task，每台扫描约 7,500 行，过滤完 1995 年以前的订单后，合计把 8,134 行广播给上层。再看右边 03 交接过来的 Fragment 3：因为 PostgreSQL 的客户分组表只切出 1 个 Split，所以 Stage 3 只实例化了 1 个 Task。但只有 1 个 Task 并不等于单条流水线——在 Task 内部，`LocalExchange` 按默认的 `task.concurrency = 16`，为接收订单和构建哈希表创建了 16 个 Driver 实例。按 16 个实例分摊，8,134 除以 16 等于 508.375，四舍五入保留两位小数就是 `EXPLAIN ANALYZE` 里的 508.38（反推 16 乘以 508.38 约等于 8,134）。这里需要特别区分：16 是创建的 Driver 实例数，并不代表同一时刻一定有 16 个操作系统线程在同时运行，实际同时跑多少线程要由 Worker 的线程池按时间片调度决定；该均值也无法直接推出瞬时并发线程数。而 Probe 侧只读 1 个 PostgreSQL Split，所以是 1 个 Driver 实例。概括起来：跨节点靠多个 Task，单节点内部靠多个 Driver 实例，每个 Driver 内部串联起一组 Operator。

**来源** [PrestoDB 0.298.1 执行概念](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/overview/concepts.rst) · [TaskManagerConfig.java (0.298.1, L79)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/TaskManagerConfig.java#L79) · [LocalExecutionPlanner.java (0.298.1, L3288–L3371)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L3288-L3371) · [源码核对笔记](driver-source-notes.md)

## 04-02 · Fragment 3 内部三条 Pipeline、Operator 链与列式 Page

**预计时间** 20:30–23:00（2.5 分钟）

**页面正文**

核对 `LocalExecutionPlanner.java`（`L3348–L3360` 写端单独注册 `DriverFactory`、`L3370` 返回读端、`L2525–L2550` 构建侧注册 `DriverFactory`、`L642–L655` 主流水线追加输出算子）确认：Fragment 3 包含 **两路 Join 输入、3 条 Pipeline**：

| Pipeline | Operator 链（PrestoDB `0.298.1`） | Driver 实例数 | 实测流经数据（默认 `AUTOMATIC`） |
| --- | --- | ---: | --- |
| **Pipeline 1（远端接收）** | `ExchangeOperator` → `LocalExchangeSinkOperator` | 16 | 接收 Fragment 4 广播的 `8,134` 行（`142.98 kB`），按 `HASH(custkey)` 本地分发 |
| **Pipeline 2（构建哈希表）** | `LocalExchangeSourceOperator` → `HashBuilderOperator` | 16 | 均值约 `508.38` 行/实例（`8,134 ÷ 16 = 508.375`），构建分区共享订单哈希表（`LookupSource`） |
| **Pipeline 3（探测与聚合）** | `ScanFilterAndProjectOperator` → `LookupJoinOperator` → `FilterAndProjectOperator` → `HashAggregationOperator` → `PartitionedOutputOperator` | 1 | `3` 行客户（`91 B`）探测订单表 → 匹配 `32` 行（`165 B`）→ 投影 `$hashvalue_17`（`724 B`）→ 局部聚合 `2` 行（`62 B`）→ `HASH [customer_group]` 输出至 Fragment 2 |

- **列式 `Page`（`Page.java L59–L110`）**：算子间并非逐行传递，而是以 `Page` 为批处理单元；内部包含 `Block[] blocks`（每列一个连续块）和 `positionCount`（批内行数）。本查询 `Output encoding: COLUMNAR`，例如 Probe 侧 `ScanProject` 输出页仅含 `custkey_0`、`customer_group` 和 `$hashvalue_13` 三个列块。
- **Build/Probe 同步**：Pipeline 2 的 16 个 `HashBuilderOperator` 实例尚未完成建表前，Pipeline 3 的 `LookupJoinOperator` 返回未完成的阻塞 Future，交还线程而非空转等待。

**图或证据** [Fragment 3 算子流水线与 Page 交接图](operator-pipeline.svg)（对照 `work/05/evidence/plan.txt` 与 `work/03/evidence/plan-analyze-default.txt`），源码核对见 [driver-source-notes.md](driver-source-notes.md)。

**口语版** Fragment 3 接收两路 Join 输入、拆成三条流水线：前两条把八千多条订单分发并建成速查表，第三条拿三位客户去查表、算出局部计数，工序之间每次按列打包传一整批记录。

**讲稿** 接下来把 Fragment 3 这个 Task 切开，看两路 Join 输入在内部如何组织成 Operator 链。对照 PrestoDB 0.298.1 `LocalExecutionPlanner` 源码可以确认：`LocalExchange` 是 Pipeline 边界——写端 `LocalExchangeSink` 挂在上一条流水线末尾并单独注册 `DriverFactory`，读端 `LocalExchangeSource` 开启下游流水线，因此 Fragment 3 虽有两路 Join 输入，但实际编译为三条 Pipeline。先看下面两块 Build 侧：由于默认计划翻转了 Join 两侧，Pipeline 1 用 16 个 Driver 实例从 Fragment 4 接收 8,134 行过滤订单并按 `custkey` 本地哈希分发，Pipeline 2 用 16 个 `HashBuilderOperator` 实例将各分区订单建成共享哈希表。再看上面那条 Probe 主流水线，1 个 Driver 实例依次串起五个算子：`ScanFilterAndProjectOperator` 从 PostgreSQL 读出 3 行客户分组；`LookupJoinOperator` 拿着这 3 行去探测建好的订单哈希表，匹配出 32 条记录，也就是企业的 21 单加零售的 11 单；接着 `FilterAndProjectOperator` 算出 `customer_group` 的哈希值；`HashAggregationOperator` 做局部计数，把 32 行压成 2 行；最后 `PartitionedOutputOperator` 按分组哈希写入输出缓冲，交给 Fragment 2 做最终汇总。注意左下角：这五个算子之间传递的不是单条记录，而是列式 `Page`，每列存成一个连续 `Block`，一次打包多行交接，降低函数调用开销并提高缓存局部性。

**来源** [LocalExecutionPlanner.java (0.298.1, L642–L655, L2525–L2550, L3288–L3371)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L3288-L3371) · [Page.java (0.298.1, L37–L110)](https://github.com/prestodb/presto/blob/0.298.1/presto-common/src/main/java/com/facebook/presto/common/Page.java#L37-L110) · [订单统计 SQL](../../demo/orders-by-group.sql) · [客户分组 SQL](../../demo/customers.sql)

## 04-03 · 同版本源码：`Driver.java` 如何驱动 Page 在算子间交接

**预计时间** 23:00–26:00（3 分钟，含交给 05）

**页面正文**

摘自 PrestoDB `0.298.1` [`Driver.java` `L436–L474`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java#L436-L474)（`processInternal` 核心循环，省略 3 行缓存分支 `L451–L454`）：

```java
for (int i = 0; i < activeOperators.size() - 1 && !driverContext.isDone(); i++) {
    Operator current = activeOperators.get(i);
    Operator next = activeOperators.get(i + 1);

    if (getBlockedFuture(current).isPresent()) { continue; }

    if (!current.isFinished() && !getBlockedFuture(next).isPresent() && next.needsInput()) {
        Page page = current.getOutput();
        current.getOperatorContext().recordGetOutput(operationTimer, page);
        // ... (FragmentResultCache 省略)
        if (page != null && page.getPositionCount() != 0) {
            next.addInput(page);
            next.getOperatorContext().recordAddInput(operationTimer, page);
            movedPage = true;
        }
    }
    if (current.isFinished()) {
        next.finish();
        next.getOperatorContext().recordFinish(operationTimer);
    }
}
```

- **背压与非阻塞调度**：循环逐对检查 `(current, next)`，先判断 `getBlockedFuture` 跳过阻塞算子，再以 `next.needsInput()` 实现下游背压；若整轮 `!movedPage`（`L511–L534`），合并阻塞 Future 并返回给 `TaskExecutor`，让出 Worker 线程。
- **时间片执行与算子回收**：外层 `processFor(Duration)`（`L310–L345`）由 `TaskExecutor` 线程池按时间片迭代调用 `processInternal`，使 Driver 实例数与物理线程数解耦、防止长查询独占线程；每轮末尾逆序关闭并移除已完成算子（`L477–L508`）。
- **统计打点衔接 05**：每次交接同步调用 `recordGetOutput` / `recordAddInput`，累计各算子的行数、字节与 CPU/Scheduled 耗时——这正是 `EXPLAIN ANALYZE` 输出算子统计的直接数据来源。

**图或证据** 上方 `Driver.java` 源码摘录（逐行分析见 [driver-source-notes.md](driver-source-notes.md)）配合 [算子流水线图](operator-pipeline.svg) 底栏四步交接流程。

**口语版** Driver 按顺序逐对检查相邻工序：下游吃得下就从上游取一页交过去并记账，上游干完就通知下游收尾，卡住时立刻把线程让给其他任务。

**讲稿** 最后我们看 PrestoDB 0.298.1 的 `Driver.java` 第 436 到 474 行，验证算子之间到底怎么交接 `Page`。整段 `processInternal` 循环非常紧凑，核心是四步。第一步，遍历 `activeOperators`，每次取相邻的一对 `current` 和 `next`，如果 `current` 处于阻塞状态——比如 `LookupJoinOperator` 还在等 16 个 `HashBuilder` 建完订单哈希表——就 `continue` 跳过。第二步，满足三个条件：上游未完成、下游未阻塞、且 `next.needsInput()` 返回真时，才调用 `current.getOutput()` 取出一页数据，这就是下游对上游的背压控制。第三步，只要取出的 `page` 非空且 `positionCount` 不为零，就调用 `next.addInput(page)` 完成交接，并把 `movedPage` 置为真。注意这里紧跟着两行统计打点：`recordGetOutput` 和 `recordAddInput`，每搬运一页，行数、字节数和耗时都会记进 `OperatorContext`。第四步，上游一旦 `isFinished()`，立刻调用 `next.finish()`，例如 Pipeline 3 里的 `HashAggregationOperator` 正是在收到 `finish()` 后才把最终的 2 行局部计数刷出来。外层的 `processFor` 按时间片循环这段逻辑，如果整轮没有任何一页移动，就返回异步 Future 让出线程。讲到这里，从架构读表、分布式计划，到 Worker 内算子交接与统计记账就全部串通了。这些读表结果、计划节点和算子统计在真实集群跑起来具体怎么看？下面交给 05 进行现场演示与实测输出解读。

**来源** [Driver.java (0.298.1, L310–L534)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java#L436-L474) · [Operator.java (0.298.1)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Operator.java) · [源码核对笔记](driver-source-notes.md) · [全场交接](../../work/01/integration.md)
