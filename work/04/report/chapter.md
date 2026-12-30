# 第 4 章　任务调度与流水线执行

## 4.1　从 Fragment 到运行时层级：Stage、Task 与调度粒度

经过查询规划与优化后，分布式执行计划已被跨节点 Exchange 切分为一棵由计划片段（Plan Fragment）组成的层次树。进入执行阶段后，PrestoDB 将静态的 Fragment 树映射为**跨节点**与**单节点内部**两级并行的运行时对象体系。[1]

首先在协调节点侧，Coordinator 为每个 Fragment 创建一个对应的逻辑阶段（Stage），用于组织阶段间的依赖关系、跟踪整体进度并协调数据分片（Split）分配。Stage 本身不直接执行数据计算，而是根据输入分布与数据源切分结果，在各个 Worker 节点上实例化为若干个任务（Task）。[1]对于处于叶子层的表扫描阶段，Coordinator 将连接器返回的 Split 持续派发给对应的 Worker Task；对于中间聚合或连接阶段，Task 则通过上游 Exchange 接收来自下层 Stage 的中间数据。一个 Task 承载单个 Fragment 在某台 Worker 上的完整运行时状态，包括输入队列、本地内存配额统计以及供下游拉取的输出缓冲区（OutputBuffer）。

进入 Worker 节点内部，本地执行规划器（`LocalExecutionPlanner`）会将 Task 收到的 Fragment 进一步编译为一条或多条流水线（Pipeline），每条流水线对应一组 `DriverFactory`。[2]凡是遇到本地哈希重分区（`LocalExchange`）或哈希连接构表侧等流水线边界（Pipeline Breaker），上游写端（如 `LocalExchangeSinkOperator`）与下游读端（如 `LocalExchangeSourceOperator`）会被切分至不同 Pipeline，从而在单机内部解耦并发度。运行时，每条 Pipeline 会依据分配到的 Split 数量或会话并发配置（`task.concurrency`，默认值为 16）实例化为若干个驱动器（Driver）。[2][3]

Driver 是 PrestoDB 中最小的并发执行与调度单元，封装了一条串联在内存中的算子（Operator）链。需要区分的是，**Driver 实例数体现的是逻辑并发度，并不等同于同一时刻在 CPU 上运行的物理线程数**。单台 Worker 在多查询并发下可能同时存在大量活跃 Driver，PrestoDB 通过节点级 `TaskExecutor` 的多级反馈队列，以固定时间片（`SPLIT_RUN_QUANTA`，默认 1 秒）将就绪的 Driver 调度到有限工作线程池上轮转执行。[4]这种协作式时间片调度既避免了为每个 Driver 绑定操作系统线程带来的上下文切换开销，也防止耗时较长的批处理分析查询长期独占 CPU 而饿死交互式短查询。

## 4.2　Worker 内部流水线执行与列式数据页（Page）

与传统数据库按“一次一行”迭代的火山模型不同，PrestoDB 在同一 Driver 内部以及跨节点的 Exchange 传输中，均以列式数据页（**Page**）作为基本的数据交换批次。[1][5]一个 `Page` 相当于一张紧凑的迷你列存表，内部维护 `Block[] blocks` 与批次行数 `positionCount`，每一列对应一个连续存储同类型值的 `Block`。[5]按页批量传递带来三方面收益：其一，一次 `getOutput()` / `addInput()` 调用可同时处理数百至数千行记录，大幅摊薄算子间虚函数调用与循环控制开销；其二，列裁剪与投影只需传递所需列的 `Block` 引用，无需反复拷贝整行字节；其三，同列数据在内存中连续排布且支持字典或游程编码，能够显著提升 CPU 缓存命中率并有利于 JVM 即时编译优化。

![Worker 内部流水线执行与背压、溢写机制](worker-pipeline.png)

图 4-1　PrestoDB 任务调度与 Worker 内部流水线执行示意。实线表示列式 Page 的正向传递，橙红虚线标出下游缓冲满时的背压反馈与阻塞暂停位置，蓝虚线表示调度指令及内存紧张时的本地磁盘溢写路径。

如图 4-1 所示，在每个调度时间片内，工作线程调用 `Driver.processFor()` 反复进入 `processInternal()` 主循环，按顺序成对扫描 `activeOperators` 中相邻的上游算子 `current` 与下游算子 `next`：[6]

1. **逐页驱动**：当确认上游未结束且下游可接收输入时，调用 `current.getOutput()` 向上游拉取一个 `Page`；若返回的 `Page` 非空且行数大于零，即调用 `next.addInput(page)` 将该页交付下游，并同步记录算子的输入输出行数、字节数与 CPU 耗时（构成 `EXPLAIN ANALYZE` 运行统计的数据来源）。
2. **结束信号传播与算子回收**：当上游算子耗尽全部 Split 或上游输入而进入 `isFinished()` 状态时，Driver 立即调用 `next.finish()` 通知下游不再有新页到达。对于哈希聚合、局部排序等需攒齐输入才能输出的有状态算子，正是在收到 `finish()` 后才会将内存中的聚合或排序结果刷出为输出 `Page`。每轮末尾，Driver 还会逆序关闭并移除已完成算子及其全部上游，尽早释放中间内存。[6]

通过这种内存内按页流水衔接，扫描、过滤、投影、连接探测等无屏障步骤能够边读边算，无需像早期批处理系统那样等待整个阶段全部落盘后再启动下游。

## 4.3　背压控制与内存紧张时的磁盘溢写机制

流水线执行虽然缩短了延迟，但如果上游扫描或网络接收速率远高于下游计算或消费速率，中间 `Page` 若无节制地堆积在内存中，就会迅速引发节点内存溢出（OOM）。PrestoDB 通过**逐级背压（Backpressure）**与**非阻塞线程让出**两项机制维持流水线稳态：[1][6]

- **算子级与阶段级背压**：在 `Driver.processInternal()` 中，向上游拉取数据必须同时满足下游未被阻塞且 `next.needsInput()` 为真；一旦下游算子内部暂存已满或繁忙，便返回 `false`，直接暂停上游继续调用 `getOutput()`。[6]这一机制还能跨越节点边界向上游传导：当某 Task 的输出缓冲区（`OutputBuffer`）因下游 Worker 或客户端拉取缓慢而写满时，`PartitionedOutputBuffer.isFull()` 返回未完成的阻塞 Future，使末端 `TaskOutputOperator` 暂停接收，进而沿着 Driver 链逐级抑制整条流水线乃至上游 Stage 的数据产出。[7]
- **非阻塞让出线程**：当某个算子正在等待远程 Exchange 数据、等待哈希连接构建侧完成建表、或等待输出缓冲与内存配额时，`Driver` 会通过 `getBlockedFuture()` 跳过该对算子；若整轮扫描没有任何一页数据流动，Driver 将所有阻塞算子的 Future 聚合并返回给 `TaskExecutor`，立即释放当前工作线程去执行其他就绪 Driver，直到任一依赖就绪触发回调后再重新入队，避免了忙等占核。[6]

除流量控制外，对于哈希聚合（Hash Aggregation）、哈希连接（Hash Join）构表侧及排序（Order By）等需要在内存中累积大量中间状态的有状态算子，单靠背压无法缩减已经驻留内存的哈希表或排序缓冲。为此，PrestoDB 引入了**可回收内存与本地磁盘溢写（Spill to Disk）机制**。[1][6][8]当 Worker 节点内存池压力逼近阈值时，内存管理器向占用大量可回收内存的算子发出内存回收请求；Driver 在每轮执行前通过 `handleMemoryRevoke()` 检测到该信号后，调用支持溢写的算子的 `startMemoryRevoke()` 方法（如 `HashAggregationOperator` 与 `HashBuilderOperator`），将其内存中按分区组织的哈希表或排序缓冲序列化写入本地磁盘并释放对应堆内存。[6][8][9]待该算子全部输入处理完毕后，再按分区将落盘文件分批读回内存完成归并或探测。磁盘溢写以增加本地磁盘 I/O 和一定查询延迟为代价，换取内存受限场景下大查询的容错能力与多租户集群的整体稳定性。

## 4.4　结果汇聚与客户端流式返回

每个 Worker Task 的计算产出首先写入本地 `OutputBuffer` 并按目标分区策略切分，由下游 Stage 的 Exchange 客户端通过 HTTP 异步拉取。沿着分布式执行计划自底向上逐层汇聚后，最终所有结果页都汇总到位于 Coordinator 侧的**根 Stage**（通常为 `SINGLE` 分区，如需要全局有序则由 `RemoteMerge` 完成多路归并）。[1]

客户端与 Coordinator 之间采用基于 HTTP 的分页游标拉取协议：客户端提交 SQL 后获得查询句柄与 `nextUri`，随后持续沿着游标流式拉取结果 `Page`，每拉取一批即可立即消费并推进游标，同时驱动 Coordinator 释放已确认的结果缓冲。对于不含全局屏障的流式查询（例如带过滤或 `LIMIT` 的明细查询），数据一旦穿过各阶段流水线抵达根 Stage，客户端即可立即收到首批结果，无需等待底层全表扫描结束，显著降低交互式分析的首行响应时间（TTFR）。相反，当查询末端包含全局排序或全局分组聚合等全量屏障算子时，根 Stage 必须等待所有上游 Worker Task 完成计算并送达最后一份中间结果后才能输出最终答案——此时单个运行较慢的 Task（长尾任务）会直接拖慢整体完成时间，这一现象将在第 5 章结合大规模并行扩展实验进一步分析。

[1]: https://trino.io/Presto_SQL_on_Everything.pdf#page=3
[2]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L3288-L3371
[3]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/TaskManagerConfig.java#L79
[4]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/executor/PrioritizedSplitRunner.java#L43-L165
[5]: https://github.com/prestodb/presto/blob/0.298.1/presto-common/src/main/java/com/facebook/presto/common/Page.java#L45-L110
[6]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java#L310-L583
[7]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/buffer/PartitionedOutputBuffer.java#L162
[8]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/HashAggregationOperator.java#L434
[9]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/HashBuilderOperator.java#L388
