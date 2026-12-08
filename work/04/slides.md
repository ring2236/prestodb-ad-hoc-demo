# 04 · Worker 执行与 Driver 源码（18:00–26:00）

接 03 的问题：选中的计划片段到了 Worker 上，具体怎么跑？三页沿着 03 标出的订单探测与聚合 Plan Fragment（具体编号待 03 基于 05 实测计划回填），依次讲「执行层级拆解 → 算子流水线与 Page 流动 → Driver 交接源码」。共用 [订单统计 SQL](../../demo/orders-by-group.sql) 和 [模拟客户分组](../../demo/customers.sql)，源码固定核对 PrestoDB `0.298.1`。

## 04-01 · 选中的计划片段到了 Worker 上，怎么拆开跑？

**预计时间** 18:00–20:30（2.5 分钟）

**页面正文**

- **Stage（逻辑阶段）**：Coordinator 对应 03 标出的 1 个 Plan Fragment（编号待 03 填入）创建 Stage；Stage 只负责建模与调度，不在 Worker 上直接运行。
- **Task（节点任务）**：Coordinator 把这个 Stage 实例化为分布在本组 `Worker 1`、`Worker 2` 上的多个 Task，分别领取各自负责的订单 Split 并维护输出缓冲。
- **Driver（算子流水线）**：每个 Task 内部同时启动多条并行的 Driver；一条 Driver 是内存中串成一排的 Operator 实例，也是 PrestoDB 最小的并发执行单元。
- **Operator & Page（算子与数据页）**：每条 Driver 里，上游 Operator 产出的不是单条记录，而是一批列式打包的 `Page`，顺着流水线交到下游 Operator。

**图或证据** [执行层级示意图](worker-execution-hierarchy.svg)（标「示意 · PrestoDB 0.298.1」，待 03 给出真实 Fragment 编号后替换标题占位；拓扑对应本组 [Compose 配置](../../compose.yaml) 中的 1 Coordinator + 2 Worker）。

**口语版** Stage 像总分工表，Task 是分到每台机器上的工位，Driver 是工位里同时开动的几条流水线，Operator 是每道工序，Page 是每次在工序间传递的一箱记录。

**讲稿** 承接刚才 03 留下的问题：他已经在执行计划里圈出了负责读订单、配客户分组并做局部计数的那个 Plan Fragment，现在这张图纸发到了我们的两台 Worker 上，具体是怎么跑起来的？看这张层级示意图，从上往下拆四层。最上面是 Stage，它是 Coordinator 用来统筹这个计划片段的逻辑外壳，自己并不下场干活。真正落到机器上的是第二层 Task：我们集群有 Worker 1 和 Worker 2 两台机器，Coordinator 就在两台 Worker 上各起一个 Task，把 TPC-H 订单切出来的 Split 分别派给它们。往 Worker 1 的 Task 里面再放大一层，就是 Driver——一个 Task 不会只排一条单线，而是同时开出多条一模一样的 Driver 流水线，并行处理分到的不同 Split。最后看 Driver 里面，就是按顺序接好的一个个 Operator 算子，每道工序之间用 `Page` 按批交接数据。记住这四个名字的包含关系：一个 Stage 拆到多台机器是多个 Task，一个 Task 里并发多条 Driver，每条 Driver 串起一排 Operator。

**来源** [PrestoDB 0.298.1 执行概念](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/overview/concepts.rst) · [Compose 拓扑](../../compose.yaml) · [源码核对笔记](driver-source-notes.md)

## 04-02 · 一条 Driver 流水线里，订单怎样一步步变成计数？

**预计时间** 20:30–23:00（2.5 分钟）

**页面正文**

以本组 SQL 的订单探测侧 Driver 为例（算子名称待 03/05 真实计划复核对齐）：

| 流水线工序（Operator） | 对订单数据做什么 | 传递给下一站的 `Page` |
| --- | --- | --- |
| 1. `ScanFilterAndProjectOperator` | 读取订单 Split，筛掉 `orderdate < 1995-01-01` 的旧订单，只投影保留 `custkey` | 仅含 `custkey` 列的批次 |
| 2. `LookupJoinOperator` | 查同 Task 内 `HashBuilderOperator` 建好的客户分组哈希表（1/2→`retail`，4→`enterprise`），丢弃无分组客户 | 命中订单对应的 `customer_group` 列批次 |
| 3. `HashAggregationOperator` | 按 `customer_group` 在内存中累加局部订单数，收到上游结束信号后刷出结果 | 局部 `(customer_group, count)` |
| 4. `PartitionedOutputOperator` | 将局部结果页写入 Task 输出缓冲，经 Exchange 交给下一 Stage 汇总最终总数 | 写入输出缓冲 |

- **什么是 `Page`**：列式迷你表（`Page.java`），内部按列存成 `Block[] blocks`，每页携带 `positionCount` 行。按批传递减少函数调用开销，也方便 CPU 连续扫列。
- **为什么会有伴生 Build 流水线**：同一 Task 中先由 `ExchangeOperator → HashBuilderOperator` 把 PostgreSQL 来的 3 条客户分组建成共享哈希表，再供多条探测 Driver 并发查表；表未建好前，`LookupJoinOperator` 通过异步 Future 阻塞让出线程，不空转占 CPU。

**图或证据** [算子流水线与 Page 交接示意图](operator-pipeline.svg)（标「示意 · PrestoDB 0.298.1」），配套算子核对见 [源码核对笔记](driver-source-notes.md)。

**口语版** 一个阶段可以同时开几条流水线。每条线上一站筛掉旧订单，下一站给订单配上客户分组，再下一站按组计数，每次传的不是一条记录，而是一整箱打包好的记录。

**讲稿** 现在把镜头推近到其中一条 Driver，看看我们的订单是怎么一步步算成零售和企业两类计数的。最左边，一个订单 Split 进入第一站 `ScanFilterAndProjectOperator`，它一边扫描 `tpch.tiny.orders`，一边把 1995 年以前的旧订单直接筛掉，而且只留下后面要用的 `custkey` 这一列，把这一批合格的客户编号打成一个 `Page` 传给第二站。大家看左下角，`Page` 不是把一行行记录拼一起，而是按列打包，每一列是一个 `Block`，一次打包好多行整箱传过去。第二站是 `LookupJoinOperator`，它拿着这箱 `custkey` 去查右侧伴生流水线 `HashBuilderOperator` 提前建好的客户分组哈希表——表里就三条：1 和 2 是 `retail`，4 是 `enterprise`。对得上的就贴上分组标签，对不上的订单直接丢掉。如果此时分组哈希表还没建完，它也不会死等占着 CPU，而是先声明阻塞把线程让给别的任务。通过连接的数据页进入第三站 `HashAggregationOperator`，在内存里给 `retail` 和 `enterprise` 各自记局部小账，等前面全部订单都跑完，再把局部统计写入最后一站输出缓冲，交给下一个 Stage 把两台 Worker 的小账加到一起。

**来源** [Page.java (0.298.1)](https://github.com/prestodb/presto/blob/0.298.1/presto-common/src/main/java/com/facebook/presto/common/Page.java#L37-L110) · [Operator.java (0.298.1)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Operator.java#L20-L93) · [订单统计 SQL](../../demo/orders-by-group.sql) · [客户分组 SQL](../../demo/customers.sql)

## 04-03 · 看源码：Driver 怎样把一页数据交给下一站？

**预计时间** 23:00–26:00（3 分钟，含交给 05）

**页面正文**

摘自 PrestoDB `0.298.1` [`Driver.java` `L436–L474`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java#L436-L474)（`processInternal` 核心循环，省略 3 行缓存分支）：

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

- **背压与非阻塞**：先查阻塞，再问 `next.needsInput()`；下游满时不催上游。若整轮没有 `Page` 流动（`!movedPage`，`L511-L534`），返回异步 Future 交还 Worker 线程。
- **时间片推进**：外层 `processFor(Duration)`（`L310-L345`）按时间片循环调用上述逻辑，防止单条流水线长期霸占线程。
- **与实测统计直接挂钩**：`recordGetOutput` / `recordAddInput` 记下的行数、字节数和耗时，正是 `EXPLAIN ANALYZE` 展示的算子运行统计来源。

**图或证据** 上方源码摘录（逐行核对记录见 [driver-source-notes.md](driver-source-notes.md)）配合 [算子流水线示意图](operator-pipeline.svg) 底栏四步交接图。

**口语版** 流水线管理员按顺序一对一对巡查：先看下一站吃不吃得下，吃得下就从上一站取一箱交过去并记账；上一站干完活就通知下一站收尾；谁卡住了就先换别的活干，不傻等。

**讲稿** 前面两页说得都很像概念，PrestoDB 代码里到底是怎么把这一箱箱 `Page` 搬来搬去的？我们直接看同版本 0.298.1 `Driver.java` 第 436 到 474 行的核心循环，其实非常干净，一共就四件事。第一，循环里每次拿相邻的两个算子 `current` 和 `next`，如果 `current` 正在等远端数据或者等哈希表，也就是 `getBlockedFuture` 有值，直接 `continue` 跳过。第二，同时确认三件事：上一站没结束、下一站没阻塞、而且下一站 `next.needsInput()` 返回真——意思是下一站腾出位置了，才调用 `current.getOutput()` 拿出一页数据，这就是天然的背压控制。第三，只要拿出来的 `page` 不为空且行数大于零，就调用 `next.addInput(page)` 递给下一站，并把 `movedPage` 记为真。大家顺便留意这两行 `recordGetOutput` 和 `recordAddInput`：每交接一页，引擎就顺手把行数、字节数和 CPU 时间记在算子账本里。第四，一旦上一站 `isFinished()`，立刻调 `next.finish()` 告诉下一站没新数据了，像局部聚合这时就会把最终计数刷出来。而外层的 `processFor` 只给每次调度一小段时间片，如果一圈下来没有任何一页在动，Driver 就把阻塞信号还给线程池，立刻让出 Worker 线程。讲到这里，从读表、计划到 Worker 内部逐页执行和记账都串起来了。那这些读表结果、计划节点和刚刚源码里记下的算子统计，在真实集群跑起来到底长什么样？下面交给 05，带大家看现场演示和真实输出。

**来源** [Driver.java (0.298.1, L310–L534)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java#L436-L474) · [Operator.java (0.298.1)](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Operator.java) · [源码核对笔记](driver-source-notes.md) · [全场交接](../../work/01/integration.md)
