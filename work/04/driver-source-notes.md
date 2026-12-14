# 04 · PrestoDB 0.298.1 Worker 执行与 Driver 源码核对笔记

本笔记按小组固定版本 **PrestoDB 0.298.1** 逐行核对 Worker 侧执行与本地计划编译源码，对照 05 发布的默认分布式计划（`work/05/evidence/plan.txt`）及 03 标注的默认计划执行统计（`work/03/plan-annotation.md`、`work/03/evidence/plan-analyze-default.txt`），直接回应 03 在交接说明中提出的源码核对项。

## 1. 核对的同版本源码路径（PrestoDB `0.298.1`）

> **路径勘误提示（供 01 同步参考）**：`README.md` 第 18 行指向的 `presto-main/.../Driver.java` 在 `0.298.1` 标签下返回 404；该版本核心执行类位于 `presto-main-base` 模块。

| 类 | PrestoDB `0.298.1` 源码路径 | 核对要点 |
| --- | --- | --- |
| `Driver` | [`presto-main-base/.../operator/Driver.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java)（869 行） | 算子链维护（`L77-L81`、`L138`）、Split 注入（`L233-L308`）、时间片调度 `processFor`（`L310-L345`）、上下游交接 `Page` 循环（`L436-L474`）、算子回收（`L477-L508`）、非阻塞让出线程（`L511-L534`） |
| `Operator` | [`presto-main-base/.../operator/Operator.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Operator.java)（102 行） | 算子契约：`isBlocked()`（`L32`）、`needsInput()`（`L40`）、`addInput(Page)`（`L46`）、`getOutput()`（`L52`）、`finish()`（`L86`）、`isFinished()`（`L92`） |
| `Page` | [`presto-common/.../common/Page.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-common/src/main/java/com/facebook/presto/common/Page.java)（498 行） | 列式批次结构：`Block[] blocks`（`L59`）、`positionCount`（`L60`）、`getChannelCount()`（`L99`）、`getPositionCount()`（`L107`） |
| `LocalExecutionPlanner` | [`presto-main-base/.../sql/planner/LocalExecutionPlanner.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java) | `createLocalExchange`（`L3288-L3371`）：读取并发度 `getTaskConcurrency(session)`（`L3301`）、挂接 `LocalExchangeSinkOperatorFactory`（`L3348-L3353`）并调用 `context.addDriverFactory(...)` 单独注册写端（`L3354-L3360`）、校验分区数与实例数一致（`L3367-L3368`）、返回 `LocalExchangeSourceOperatorFactory` 开启下游（`L3370`）；`HashBuilderOperatorFactory`（`L2525-L2550`）、主流水线输出算子（`L642-L655`）、`ScanFilterAndProjectOperatorFactory`（`L1636`）、`FilterAndProjectOperatorFactory`（`L1661`）、`HashAggregationOperatorFactory`（`L3613`） |
| `TaskManagerConfig` | [`presto-main-base/.../execution/TaskManagerConfig.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/TaskManagerConfig.java) | `task.concurrency` 默认值为 `16`（`L79`、`L479-L485`） |
| 官方执行模型文档 | [`presto-docs/.../overview/concepts.rst`](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/overview/concepts.rst) | Stage（仅在 Coordinator 建模调度）、Task（Worker 执行实例）、Driver（最小并发执行单元）、Operator（算子） |

## 2. 回应 03 交接核对：默认计划 Fragment 3 的真实 Pipeline 与 Driver 数量

05 的正式默认计划（`work/05/evidence/plan.txt`）与 03 的分布式计划（`work/03/evidence/plan-distributed.txt`）在 Fragment 划分、分布策略和算子结构上完全一致。在默认 `join_distribution_type = AUTOMATIC` 下，因 PostgreSQL 无统计信息，优化器翻转了 Join 两侧：

- **Fragment 4 `[tpch:orders:15000]`（2 个 Task）**：`ScanFilterProject` 扫描 `tpch.tiny.orders`（15,000 行，单 Task 约 7,500 行），过滤 `orderdate >= DATE '1995-01-01'`（过滤率 45.77%）后输出 **8,134 行（142.98 kB）** 的 `[custkey, $hashvalue]`，以 `BROADCAST` 发往 Fragment 3。
- **Fragment 3 `[SOURCE]`（1 个 Task）**：因 `pg.public.customer_groups` 仅产生 1 个 Split，Coordinator 仅在 1 台 Worker 上启动 1 个 Task。

### 核对结论 1：Fragment 3 对应 **两路 Join 输入、3 条 Pipeline**

03 最初将两路 Join 输入推测为两条流水线。核对 `LocalExecutionPlanner.createLocalExchange`（`L3288–L3371`）确认：**`LocalExchange` 是 Pipeline 边界（pipeline breaker）**：

- `L3348–L3360`：给上游 `RemoteSource[4]` 末尾挂接 `LocalExchangeSinkOperatorFactory`（`L3348–L3353`），并通过 `context.addDriverFactory(...)`（`L3354–L3360`）将写端单独封装注册为一条独立的 Pipeline；
- `L3370`：下游以 `LocalExchangeSourceOperatorFactory` 作为起点，继续拼接 `HashBuilderOperatorFactory` 并注册 Build 侧 `DriverFactory`（`L2525–L2550`），构成第二条 Pipeline；
- `L642–L655`：Probe 侧主流水线串接扫描、探测 Join、投影、局部聚合后追加输出算子，构成第三条 Pipeline。

因此，Fragment 3 在单个 Task 内实际包含 **两路 Join 输入、3 条 Pipeline（3 组 `DriverFactory`）**：

| Pipeline | 算子链（PrestoDB `0.298.1` Operator 类） | 对应计划节点 | Driver 实例数 | 实测行数（`work/03/evidence/plan-analyze-default.txt`） |
| --- | --- | --- | ---: | --- |
| **Pipeline 1（Build 接收与本地分发）** | `ExchangeOperator` → `LocalExchangeSinkOperator` | `RemoteSource[4]` → `LocalExchange[HASH][$hashvalue_14]`（写端） | 16 | 输入/输出 `8,134` 行（`142.98 kB`），每 Driver 实例均值约 `508.38` 行 |
| **Pipeline 2（构建哈希表）** | `LocalExchangeSourceOperator` → `HashBuilderOperator` | `LocalExchange[HASH]`（读端）→ `InnerJoin` Build 侧 | 16 | 输入 `8,134` 行（`142.98 kB`），每 Driver 实例均值约 `508.38` 行，构建分区共享 `LookupSource` |
| **Pipeline 3（探测、投影、局部聚合与输出）** | `ScanFilterAndProjectOperator` → `LookupJoinOperator` → `FilterAndProjectOperator` → `HashAggregationOperator` → `PartitionedOutputOperator` | `ScanProject (pg)` → `InnerJoin` Probe 侧 → `Project ($hashvalue_17)` → `Aggregate(PARTIAL)` → `HASH [customer_group]` 输出 | 1 | `ScanProject` 读 `3` 行 → `InnerJoin` 输出 `32` 行（`165 B`）→ `Project` 仍 `32` 行（`724 B`）→ `Aggregate(PARTIAL)` 输出 `2` 行（`62 B`） |

### 核对结论 2：Build 侧 16 个 Driver 实例与均值的推导（区分实例数与实际运行线程数）

- 核对 `TaskManagerConfig.java`（`L79`、`L479–L485`）：仓库 `demo/worker.properties` 未覆写 `task.concurrency`，采用默认并发度 **`16`**。
- 核对 `LocalExecutionPlanner.java`（`L3301`、`L3367–L3368`）：`LocalExchange[HASH]` 在未指定实例数时读取会话并发度 `getTaskConcurrency(session)`（`L3301`），并校验下游 Driver 实例数与本地交换分区数一致（`L3367`：`verify(context.getDriverInstanceCount().getAsInt() == localExchangeFactory.getBufferCount(), ...)`）。
- 均值推导（保留两位小数近似）：按 `16` 个 Build Driver 实例分摊 `8,134` 行，`8,134 ÷ 16 = 508.375 ≈ 508.38`，四舍五入保留两位小数后与 `EXPLAIN ANALYZE` 报告的 `avg.: 508.38 rows` 吻合（反推 `16 × 508.38 ≈ 8,134`）。
- **实例数 vs. 实际同时运行的线程数**：`16` 是为该 `LocalExchange` 分区创建的 **Driver 实例数（逻辑并发度）**，并不等同于同一时刻必然有 `16` 个操作系统线程并行运行；实际同时运行的线程数取决于 Worker 上 `TaskExecutor` 线程池配置与 CPU 核数，并由 `Driver.processFor(Duration)` 按时间片协作调度。因此 `avg.: 508.38 rows` 只能说明输入按 16 个 Driver 实例分摊，无法推出同一时刻运行了多少线程。
- Probe 侧 `ScanProject` 仅领到 PostgreSQL 的 1 个 Split，故只启动 **1 个 Probe Driver 实例**（`avg.: 3.00 rows` → `avg.: 32.00 rows` → `Output: 2 rows`）。

## 3. `Driver.processInternal` 核心交接代码（0.298.1，`L436–L474`）

下面是 `Driver.java` 第 436–474 行原文（省略与本查询无关的 3 行 `FragmentResultCache` 分支 `L451–L454`）：

```java
// Driver.java (PrestoDB 0.298.1, L436-L474)
for (int i = 0; i < activeOperators.size() - 1 && !driverContext.isDone(); i++) {
    Operator current = activeOperators.get(i);
    Operator next = activeOperators.get(i + 1);

    // skip blocked operator
    if (getBlockedFuture(current).isPresent()) {
        continue;
    }

    // if the current operator is not finished and next operator isn't blocked and needs input...
    if (!current.isFinished() && !getBlockedFuture(next).isPresent() && next.needsInput()) {
        // get an output page from current operator
        Page page = current.getOutput();
        current.getOperatorContext().recordGetOutput(operationTimer, page);

        // (L451-L454: FragmentResultCache 缓存记录，此处省略)

        // if we got an output page, add it to the next operator
        if (page != null && page.getPositionCount() != 0) {
            next.addInput(page);
            next.getOperatorContext().recordAddInput(operationTimer, page);
            movedPage = true;
        }

        if (current instanceof SourceOperator) {
            movedPage = true;
        }
    }

    // if current operator is finished...
    if (current.isFinished()) {
        // let next operator know there will be no more data
        next.finish();
        next.getOperatorContext().recordFinish(operationTimer);
    }
}
```

### 逐行机制要点

1. **`L436–L438`（相邻算子配对）**：按 `activeOperators` 列表顺序遍历每对相邻算子 `(current, next)`；构造方法 `L138` 约束每条 Driver 至少包含两个算子。
2. **`L441–L443`（非阻塞跳过）**：`getBlockedFuture(current)`（`L670–L690`）检查内存回收、`operator.isBlocked()` 与内存等待 Future。例如 Pipeline 3 的 `LookupJoinOperator` 在 Pipeline 2 的 16 个 `HashBuilderOperator` 尚未完成建表前处于阻塞状态，Driver 不会忙等。
3. **`L446`（背压判断）**：仅当 `!current.isFinished()`、下游未阻塞且 `next.needsInput() == true` 时才从上游拉取 `Page`，下游满载时自动抑制上游产出。
4. **`L448–L461`（按页交接与统计采样）**：`current.getOutput()` 返回列式 `Page`（允许为 `null`），非空且 `page.getPositionCount() != 0` 时调用 `next.addInput(page)` 交付下游并置 `movedPage = true`。`recordGetOutput` 与 `recordAddInput` 将每个算子的处理行数、字节数与 CPU/Scheduled 耗时累计到 `OperatorContext`，直接构成 `EXPLAIN ANALYZE` 中各算子的运行统计。
5. **`L469–L473`（结束传播）**：上游 `isFinished()` 后调用 `next.finish()`，通知下游输入已耗尽。对 Pipeline 3 中的 `HashAggregationOperator` 而言，收到 `finish()` 后才刷出 2 行局部聚合结果（`enterprise` 与 `retail`）。

## 4. 时间片调度、算子回收与列式 `Page`（0.298.1）

- **时间片推进（`Driver.java` `L310–L345`）**：`processFor(Duration duration)` 在单个时间片 `maxRuntime` 内循环执行 `processInternal`，时间片用尽、Driver 结束或返回未完成 Future 即释放 Worker 线程。
- **已完成算子回收（`Driver.java` `L477–L508`）**：每轮末尾逆序扫描 `activeOperators`，关闭并移除已完成算子及其全部上游，对新队首算子调用 `finish()` 加速释放内存。
- **非阻塞让出（`Driver.java` `L511–L534`）**：若整轮 `movedPage == false`，汇总所有阻塞算子的 Future 并通过 `firstFinishedFuture` 返回给 `TaskExecutor`，同时记录阻塞时间，避免空转占核。
- **列式 `Page`（`Page.java` `L59–L110`）**：`Page` 由 `Block[] blocks`（每列一个连续块）和 `positionCount`（批内行数）构成；本查询 `Output encoding: COLUMNAR`，Fragment 3 Probe 侧 `ScanProject` 产出的页仅含 `custkey_0`、`customer_group` 与预计算哈希列 `$hashvalue_13`。
