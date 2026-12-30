# 第 4 章　任务调度与流水线执行

分布式执行计划切分为若干计划片段（Plan Fragment）后，Coordinator 为每个片段创建逻辑阶段（Stage）以跟踪进度，并按数据分片（Split）将其拆分为多个任务（Task）下发到各 Worker 并行运行。[1]Stage 仅驻留协调节点负责调度，真正承担计算与内存管理的是各 Worker 上的 Task。

进入 Worker 内部，本地规划器把 Task 负责的片段编译为一条或多条流水线（Pipeline），每条可实例化为多个驱动器（Driver）。Driver 是内存中串联一组算子（Operator）的最小调度单元，共享节点线程池并按时间片轮转推进，因此逻辑实例数不等同于同一时刻运行的物理线程数。如图 4-1 所示，相邻算子不逐行交换数据，而是以列式数据页（Page，每列为一个连续 `Block`）为批次逐页交接，既摊薄函数调用开销，也提升缓存局部性。[1][2]

![Worker 内部流水线执行与背压、溢写机制](worker-pipeline.png)

图 4-1　PrestoDB 任务调度与 Worker 内部流水线执行示意。实线表示列式 Page 的正向传递，橙红虚线标出下游缓冲满时的背压反馈与阻塞暂停位置，蓝虚线表示调度指令及内存紧张时的本地磁盘溢写路径。

为防止上下游速率失衡导致内存溢出，Driver 在主循环中逐对检查相邻算子：仅当下游未阻塞且 `needsInput()` 为真时，才向上游调用 `getOutput()` 取页交付。一旦下游繁忙或输出缓冲区写满，背压机制便在交接处暂停上游产出，并在整轮无页移动时返回异步 Future 让出工作线程，避免数据积压与空转占核。[2][3]若哈希连接、哈希聚合或排序等有状态算子使可回收内存逼近上限，引擎还会触发内存回收，将其哈希表或排序缓冲溢写（Spill）至本地磁盘以释放内存，随后分批读回合并，以磁盘 I/O 换取查询免于内存溢出失败。[2][4]

各中间 Task 的产出页经输出缓冲与 Exchange 逐层汇总至 Coordinator 侧的根 Stage。最终，客户端通过 HTTP 分页游标流式拉取结果页；除全局排序、全局聚合等全量屏障算子外，客户端可边算边取，有效缩短首行响应时间。[1]

[1]: https://trino.io/Presto_SQL_on_Everything.pdf#page=3
[2]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java#L310-L583
[3]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/buffer/PartitionedOutputBuffer.java#L162
[4]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/HashAggregationOperator.java#L434
