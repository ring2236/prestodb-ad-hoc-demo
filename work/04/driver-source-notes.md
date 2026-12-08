# 04 · PrestoDB 0.298.1 Worker 执行与 Driver 源码核对笔记

本笔记按小组固定版本 **PrestoDB 0.298.1** 逐行核对 Worker 侧执行核心源码，用于支撑 [逐页内容和讲稿](slides.md) 中的术语口径、代码摘录与行号溯源，并列出收到 03 的真实执行计划后需要对齐的占位项。

## 1. 核对的同版本源码路径

> **路径勘误提示（供 01 同步参考）**：`README.md` 第 18 行指向的 `presto-main/.../Driver.java` 在 `0.298.1` 标签下返回 404；该版本中核心执行类已迁移至 `presto-main-base` 模块。下文全部使用 `0.298.1` 实测可达的原始路径。

| 类 | PrestoDB `0.298.1` 源码路径 | 核对要点 |
| --- | --- | --- |
| `Driver` | [`presto-main-base/.../operator/Driver.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java)（869 行） | 算子链维护（`L77-L81`、`L138`）、Split 注入（`L233-L308`）、时间片调度 `processFor`（`L310-L345`）、上下游交接 `Page` 循环（`L436-L474`）、完成回收（`L477-L508`）、非阻塞让出线程（`L511-L534`） |
| `Operator` | [`presto-main-base/.../operator/Operator.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Operator.java)（102 行） | 算子统一契约：`isBlocked()`（`L32`）、`needsInput()`（`L40`）、`addInput(Page)`（`L46`）、`getOutput()`（`L52`）、`finish()`（`L86`）、`isFinished()`（`L92`） |
| `Page` | [`presto-common/.../common/Page.java`](https://github.com/prestodb/presto/blob/0.298.1/presto-common/src/main/java/com/facebook/presto/common/Page.java)（498 行） | 列式批次结构：`Block[] blocks` 每列一个块（`L59`）、`positionCount` 批次行数（`L60`）、`getChannelCount()`（`L99`）、`getPositionCount()`（`L107`） |
| 官方执行模型文档 | [`presto-docs/.../overview/concepts.rst`](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/overview/concepts.rst) | Stage（仅用于 Coordinator 建模，不直接在 Worker 运行）、Task（Stage 在 Worker 上的执行实例）、Driver（Task 内并行算子链，最小并发单元）、Operator（消费/变换/产出数据） |

同时已核对 `0.298.1` 中与本组 [订单统计 SQL](../../demo/orders-by-group.sql) 相关的常见 Operator 类均存在：

- `com.facebook.presto.operator.ScanFilterAndProjectOperator`（表扫描 + 过滤 + 投影融合算子）
- `com.facebook.presto.operator.LookupJoinOperator`（Hash Join 探测侧算子）
- `com.facebook.presto.operator.HashBuilderOperator`（Hash Join 构表侧算子）
- `com.facebook.presto.operator.HashAggregationOperator`（哈希聚合算子）
- `com.facebook.presto.operator.ExchangeOperator`（从上游 Stage 拉取远程数据页）
- `com.facebook.presto.operator.repartition.PartitionedOutputOperator` / `com.facebook.presto.operator.TaskOutputOperator`（将输出页写入 Task 输出缓冲）

## 2. `Driver.processInternal` 核心交接代码（0.298.1，`L436–L474`）

下面是 `Driver.java` 第 436–474 行原文（仅省略与本组查询无关的 3 行 `FragmentResultCache` 分支判断 `L451-L454`，PPT 展示时以 `// ...` 注明省略）：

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

        // (L451-L454: 可选 FragmentResultCache 缓存记录，此处省略)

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

### 逐行讲解要点（供 04-03 页讲稿使用）

1. **`L436–L438`（相邻配对遍历）**：按 `activeOperators` 列表顺序，每次取出相邻的一对算子 `current`（上一站）和 `next`（下一站）。构造方法 `L138` 保证一条 Driver 至少有两个算子（输入端与输出端）。
2. **`L441–L443`（跳过阻塞算子）**：调用 `getBlockedFuture(current)`（定义见 `L670-L690`，依次检查内存回收、`operator.isBlocked()`、内存等待）。若上一站正被阻塞（如等待远端数据或等待 Join 哈希表建完），跳过这一对，不原地死等。
3. **`L446`（交接前提三联检）**：只有当「上一站还没结束」且「下一站没被阻塞」且「下一站 `next.needsInput()` 为真（吃得下新一批数据）」时，才推进一次数据交接。这天然形成了**背压（backpressure）**：下游来不及消化时，上游不会被盲目催产出。
4. **`L448–L449`（取出一页并记账）**：调用 `current.getOutput()` 拿到一个列式 `Page`（可能为 `null`，表示这一轮还没凑够输出），随后 `recordGetOutput(...)` 把该算子的输出行数、字节数和耗时记入 `OperatorContext`——这正是 05 号演示 `EXPLAIN ANALYZE` 里每个算子统计数字的来源。
5. **`L457–L461`（非空页递给下一站）**：确认 `page != null && page.getPositionCount() != 0` 后，调用 `next.addInput(page)` 完成交接，并 `recordAddInput(...)` 记账，同时标记 `movedPage = true`。
6. **`L469–L473`（结束信号向下游传播）**：一旦上一站 `current.isFinished()`，立即调用 `next.finish()` 通知下一站「后面不会再有新数据页了」。例如聚合算子收到 `finish()` 后才会把汇总好的分组计数刷出。

## 3. 调度节奏与非阻塞机制补充（0.298.1）

- **时间片推进（`L310–L345` `processFor(Duration duration)`）**：Worker 线程并非把一条 Driver 一口气跑完，而是给它分配一个时间片（`maxRuntime`），在 `do { ... } while (System.nanoTime() - start < maxRuntime && !isFinishedInternal())` 中反复调用 `processInternal`。时间片到点或遇阻塞就交还线程，避免大查询长期霸占 Worker 线程。
- **已完成算子前向清理（`L477–L508`）**：每次循环后从后往前检查 `activeOperators`，若某算子已完成，则关闭并移除它及它之前的所有上游算子，并对新的队首算子调用 `finish()`，及时释放内存。
- **非阻塞让出线程（`L511–L534`）**：如果整轮循环 `movedPage == false`（没有任何一页数据流动），Driver 收集所有阻塞算子的 `ListenableFuture`，用 `firstFinishedFuture` 合成一个唤醒信号返回给调度器并记录阻塞时间；在任意一个算子就绪前，不占用 CPU 线程。

## 4. `Page` 的列式组织（0.298.1，`Page.java`）

- `Page` 是一张「迷你临时表」：内部维护 `Block[] blocks`（`L59`）和 `int positionCount`（`L60`）。
- 每一列对应一个 `Block`（`getChannelCount()` 返回列数，`L99`），每个 `Block` 内紧凑存放同类型的 `positionCount` 个值（`getPositionCount()` 返回行数，`L107`）。
- 对本组订单查询来说，上游扫描过滤后传给 `LookupJoinOperator` 的每个 `Page` 只需要携带有效列（如 `custkey`），一次按批搬运而不是一行一行调用虚函数，减少调用开销并更利于 CPU 缓存。

## 5. 待 03 / 05 交付后的对齐清单

当前本段按 `agent.md` 并行推进，示意图与讲稿中的计划片段编号和算子具体名称已标注「示意 / 待对齐」。待 05 发布真实 `EXPLAIN (TYPE DISTRIBUTED)` 与 `EXPLAIN ANALYZE` 输出、03 标注完主计划片段后，04 只需核对并回填以下四项：

| 对齐项 | 当前示意写法 | 依赖来源 | 回填位置 |
| --- | --- | --- | --- |
| 选中的 Fragment 编号 | 「03 标出的订单探测与聚合 Fragment（编号待 03 填入）」 | 03 的计划标注（基于 05 的 `plan` 输出） | `slides.md`（04-01/04-02）、两张 SVG 标题副标 |
| 该 Fragment 内的实际算子顺序 | `ScanFilterAndProjectOperator` → `LookupJoinOperator` → `HashAggregationOperator` → `PartitionedOutputOperator`（或部分聚合在独立 Fragment 时调整终点算子） | 05 的 `EXPLAIN (TYPE DISTRIBUTED)` 与 `EXPLAIN ANALYZE` | `operator-pipeline.svg`、`slides.md`（04-02） |
| Build 侧客户分组如何进入同 Task | `ExchangeOperator` → `HashBuilderOperator`（视默认策略为 BROADCAST 或 PARTITIONED） | 05 的默认 `plan` 输出 | `operator-pipeline.svg`、`slides.md`（04-02） |
| 算子级实测计数衔接语 | 暂引用 01 预跑口径（零售 11 单、企业 21 单）作预期说明，实测行数/页数留给 05 现场展示 | 05 的 `EXPLAIN ANALYZE` 证据路径 | `slides.md`（04-03） |
