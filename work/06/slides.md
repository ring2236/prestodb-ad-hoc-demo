# 06　BROADCAST 与 PARTITIONED 的实验对比

本段占全组 34:00–40:00，共四页正文。05 已经演示了两个固定策略的计划和结果。这里沿着同一条 SQL 追踪客户 4 的订单，再讨论数据交换、耗时和资源代价。

[四页 PowerPoint，含讲者备注](preview/06-join-comparison.pptx)　[两页流程图源文件](join-comparison.drawio)　[矢量预览](join-comparison.svg)

| 页码 | 全组时间 | 用时 | 讲解重点 |
| --- | --- | ---: | --- |
| 06-01 | 34:00–35:20 | 1:20 | 对比两台机器分别查名单和同一客户的订单集中匹配 |
| 06-02 | 35:20–36:50 | 1:30 | 沿 RemoteSource 找上游片段，核对两侧输入 |
| 06-03 | 36:50–38:50 | 2:00 | 对照全查询 Shuffle、耗时与节点峰值总内存 |
| 06-04 | 38:50–40:00 | 1:10 | 解释相对差和绝对差，给出选型建议 |

实验记录来自 05 于 2026 年 12 月 8 日采集的[双 Worker 实验](https://github.com/ring2236/prestodb-ad-hoc-demo/tree/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence)。[03 的固定策略 EXPLAIN](https://github.com/ring2236/prestodb-ad-hoc-demo/tree/c0c4c5b3080a92638055802a221ab24bbee60c9a/work/03/evidence)只用于核对结构，所有运行数字均以 05 的记录为准。下文链接固定到对应的提交，合稿时可分别在 `work/03/evidence/` 和 `work/05/evidence/` 找到同名文件。

## 06-01　两种 Join 策略如何匹配订单与客户？

**时间**　34:00–35:20，用时 1:20。

**核心信息**　这次固定为 BROADCAST 时，每台 Worker 都收到完整的客户名单，分别匹配本地订单。固定为 PARTITIONED 时，Presto 按客户编号给两张表做哈希分区，同一客户的记录和订单在同一分区匹配。

**口语版**　广播时，每人拿一份名单，查自己手里的订单。分区时，同一个客户的资料和订单交给同一个人查。

**页面正文与证据**

- **共同起点**　客户 4 属于企业组，筛选日期后共有 21 笔订单。为了说明数据如何移动，假设 Worker 1 读到其中 9 笔，Worker 2 读到另外 12 笔。
- **左图的广播**　两台 Worker 各收到一份含客户 1、2、4 的完整名单。第一台为企业组计入 9 笔，第二台计入 12 笔。名单复制了两份，每笔订单依然只匹配一次。
- **右图的分区**　两张表使用相同的哈希分区规则。假设客户 4 所在的分区由 Worker 2 负责，Worker 1 就要把那 9 笔订单发给 Worker 2。客户 4 的分组记录和全部 21 笔订单在这里匹配。其他编号按同一规则分发。
- **衔接下一页**　跟踪同一客户能解释两种策略怎样得到相同结果。接着查看执行计划里的 `RemoteSource`，判断哪一侧经过了远程交换。

**数据口径**　客户 4 的 21 笔订单与企业组归属来自 05 的 `check.tsv`。9 笔和 12 笔的拆分及具体 Worker 归属仅用于示意。完整查询有 8,134 行过滤后的订单（Probe）和 3 行客户记录（Build），以 `o.custkey = c.custkey` 匹配，得到 32 行。其余 11 行来自零售组。

**图表**　[可编辑图源第 1 页](join-comparison.drawio)　[SVG 上半图](join-comparison.svg#06-01)

### 逐页讲稿

刚才我们查到，企业组的 21 笔订单都来自客户 4。订单上有客户编号，可要知道客户属于哪一组，还得查客户名单。假设两台 Worker 分别读到 9 笔和 12 笔，怎么让它们都查到分组？

先看左边。名单只有三行，给每台机器各发一份，两台都能查到客户 4 属于企业组。那名单复制了两份，订单会算成 42 笔吗？不会。第一台只数自己的 9 笔，第二台只数自己的 12 笔，加起来还是 21 笔。

再看右边。两张表都对客户编号做同样的哈希计算，编号相同就分到一起。假设编号 4 归第二台，第一台就把那 9 笔订单发过去。第二台收到客户 4 的分组记录，就能匹配全部 21 笔订单。每台机器只需要存自己分区的那部分名单。

这次，Presto 用客户名单建哈希表，这一侧叫 Build。订单按编号来查，这一侧叫 Probe。接下来，我们从执行计划里找一找，哪一侧发生了远程交换？

### 数据与来源

- [05　check.tsv，L1–L6](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/check.tsv#L1-L6)
- [05　environment.json，L1–L16](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/environment.json#L1-L16)
- [05　broadcast-analyze.txt，L52–L83](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/broadcast-analyze.txt#L52-L83)
- [05　partitioned-analyze.txt，L52–L93](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/partitioned-analyze.txt#L52-L93)
- [orders-by-group.sql](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/df37e6fc87c9fb652604251f85a30762088cbea0/demo/orders-by-group.sql)

## 06-02　从执行计划看两种策略的数据流向

**时间**　35:20–36:50，用时 1:30。

**核心信息**　固定策略下，Fragment 3 的 InnerJoin 都输出 32 行。广播在本片段扫描订单，分区从两个上游片段接收数据。

**口语版**　两边都对上了 32 笔订单。看接收端的编号，就能查清哪张表从其他片段送过来。

**页面正文与证据**

两幅图都从上往下读。橙色箭头表示可跨节点的远程 Exchange 边界，由上游的 `Output partitioning` 和下游的 `RemoteSource` 共同定位。灰色箭头包括本地扫描、节点内的 `LocalExchange` 和 Join 计算。图中的算子是同一 Join 的物理输入统计，底部 `InnerJoin` 汇总计划节点的分布和输出。

| Fragment 3 的输入或输出 | 固定 BROADCAST | 固定 PARTITIONED |
| --- | --- | --- |
| 订单路径 | 本片段 `ScanFilterProject` 读取 15,000 行，过滤后 8,134 行 | Fragment 4 按 `HASH [custkey]` 输出，`RemoteSource[4]` 接收 8,134 行 |
| 客户路径 | Fragment 4 输出 3 行，以 `BROADCAST` 分发，`RemoteSource[4]` 累计接收 6 行 | Fragment 5 按 `HASH [custkey_0]` 输出，`RemoteSource[5]` 接收 3 行 |
| Probe 算子 `LookupJoinOperator` | 8,134 行，146,412 B | 8,134 行，146,412 B |
| Build 算子 `HashBuilderOperator` | 6 行，182 B | 3 行，91 B |
| `InnerJoin[PlanNodeId 4]` | `REPLICATED`，32 行 | `PARTITIONED`，32 行 |

`custkey_0` 是客户侧的计划符号。图里把输出分区规则简写成 `HASH[custkey]` 和 `HASH[custkey_0]`，省略内部哈希变量。源表有三行，广播时每个 Worker 都接收一份，累计输入为 3 × 2 = 6 行。Join 输出的 32 行经过分组聚合才成为最终两行，分别是企业 21 单、零售 11 单。

前面 03、04 讲解的默认 `AUTOMATIC` 计划见 `plan.txt`。默认计划的 Fragment 4 广播过滤后的订单。固定 BROADCAST 时，Fragment 4 广播客户名单。仅凭 `REPLICATED` 无法判断被复制的是哪张表。

**图表**　两幅精简计划图。橙色箭头标记远程 Exchange 边界，灰色箭头标记本地计算。 [流程图第 2 页](join-comparison.drawio)　[SVG 下半图](join-comparison.svg#06-02)

### 逐页讲稿

这两张图只保留 Join 附近的部分。03 和 04 讲的是默认的 AUTOMATIC 计划，当时广播的是订单。这里固定了策略，左图广播的是客户名单。判断谁被广播，要沿着接收端的编号往回找。

先看左边的 RemoteSource，方括号里是 4。回到 Fragment 4，它从 PostgreSQL 读出了三行客户数据。两个 Worker 各收到三行，所以建哈希表的算子累计读到六行、182 字节。客户仍然只有三位。

旁边的订单直接在 Fragment 3 里扫描，原来一万五千行，日期过滤后有八千一百三十四行进入 Join。整个订单分支都留在本地。

右边有两个远程入口。4 号送来订单，5 号送来客户名单。图里的 custkey 和 custkey_0 都指客户编号。两边按这个编号分区，建表端累计只读三行、91 字节。收到数据以后，LocalExchange 负责在节点内部再分配。

最后看两张图的底部。两次 Join 都匹配出 32 行，后面才汇总成企业和零售两组。既然输出相同，多出来的那条订单交换路径，究竟带来多少开销？

### 数据与来源

- [03　plan-distributed-BROADCAST.txt，L31–L58](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/c0c4c5b3080a92638055802a221ab24bbee60c9a/work/03/evidence/plan-distributed-BROADCAST.txt#L31-L58)
- [03　plan-distributed-PARTITIONED.txt，L31–L65](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/c0c4c5b3080a92638055802a221ab24bbee60c9a/work/03/evidence/plan-distributed-PARTITIONED.txt#L31-L65)
- [05　plan.txt，L31–L60](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/plan.txt#L31-L60)
- [05　broadcast-analyze.txt，L38–L83](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/broadcast-analyze.txt#L38-L83)
- [05　partitioned-analyze.txt，L38–L93](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/partitioned-analyze.txt#L38-L93)
- [05　join-inputs.tsv，L1–L13](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/join-inputs.tsv#L1-L13)

## 06-03　两种策略的 Shuffle、查询耗时与内存对比

**时间**　36:50–38:50，用时 2:00。

**核心信息**　以 PARTITIONED 为基准，BROADCAST 的全查询 Shuffle 数据量中位数低 97.80%，查询耗时中位数低 3.24%。两者的节点峰值总内存中位数都是 3.00 MB。

**口语版**　广播让整条查询少交换了约 129 kB 数据，两组耗时中位数只差约 6 毫秒。

**页面正文与证据**

PrestoDB 0.298.1（节点报告 `0.298.1-9e1b45f`），1 个 Coordinator、2 个活跃 Worker，使用 TPC-H tiny 及 PostgreSQL 16。同一条 SQL、同一份数据，每种策略先热身一次，再交替各运行三次。各指标分别取中位数。Join 输出行数单独从两份固定策略的 `EXPLAIN ANALYZE` 中读取。

| 指标 | BROADCAST | PARTITIONED | 证据字段 |
| --- | ---: | ---: | --- |
| Probe 输入 | 8,134 行 | 8,134 行 | `LookupJoinOperator.inputPositions` |
| Build 累计输入 | 6 行 | 3 行 | `HashBuilderOperator.inputPositions` |
| Join 输出 | 32 行 | 32 行 | 两份计划的 `InnerJoin` 输出 |
| 全查询 Shuffle 行数 | 35 | 8,155 | `shuffledPositions` |
| 全查询 Shuffle 数据量 | 2.89 kB | 131.48 kB | `shuffledDataSize` |
| 查询耗时 | 193.09 ms | 199.55 ms | `elapsedTime` |
| 节点峰值总内存 | 3.00 MB | 3.00 MB | `peakNodeTotalMemory` |

**计算依据**

- 以 PARTITIONED 为基准，Shuffle 数据量差为 131.48 − 2.89 = 128.59 kB，相对少 128.59 ÷ 131.48 ≈ 97.80%。131.48 ÷ 2.89 ≈ 45.5，广播的交换量约为分区的 1/45.5。
- 耗时中位数差为 199.55 − 193.09 = 6.46 ms，相对低 6.46 ÷ 199.55 ≈ 3.24%。这是两组中位数之差。
- `comparison.tsv` 的 6 条 SELECT 用 `queryId` 关联 `join-inputs.tsv` 的 12 条算子输入。同一策略的三个输入读数一致。两份 `EXPLAIN ANALYZE` 另行执行，不能拿其算子耗时代替 SELECT 的端到端耗时。
- 全查询 Shuffle 包含后续聚合、排序等环节的交换。不要把它解释为 Join 内部的网络字节数，也不要把算子输入字节数与全查询 Shuffle 直接相加。
- 节点峰值总内存的统计范围包含其他算子。三行小表无法验证大规模广播的资源代价。此处未使用 `peakUserMemoryReservation`。

第 3 页的两张原生图表都可以在 PowerPoint 中选中并编辑数据。各自工作表的第 2–3 行存放图表数值，第 5–6 行给出来源，第 9–14 行附六次实测。

**图表**　两幅从零起算的 PowerPoint 原生柱状图，分别使用 kB 和 ms。节点峰值总内存单独列出。 [PPT 第 3 页](preview/06-join-comparison.pptx)

### 逐页讲稿

这一页看普通 SELECT 的六次正式运行。我们用同一套 PrestoDB 集群，一个 Coordinator、两个 Worker，数据还是 TPC-H 的订单和 PostgreSQL 的客户名单。SQL 和数据都保持不变。两种策略各热身一次，再交替跑三轮，分别取中位数。

先看左图。灰色的分区策略，整条查询的 Shuffle 数据量是 131.48 kB。橙色的广播策略只有 2.89 kB，小到几乎贴着横轴。用分区作为基准，广播少了约百分之九十七点八，换句话说，分区的交换量大约是广播的 45.5 倍。

再看行数。广播是 35 行，分区是 8,155 行。这里可能有人会问，刚才广播明明只接收了六行客户数据，怎么现在变成了三十五行？

因为刚才看的是 Join 的一个输入端，这里统计的是整条查询。后面的聚合、排序也有数据交换。所以我们能用这两个数比较全查询的通信开销，不能把它们直接当作 Join 单独产生的网络流量。

右图也从零开始画。广播耗时中位数约 193 毫秒，分区约 200 毫秒。按原始读数相减，差了 6.46 毫秒，只低了百分之三点二四。

再看节点峰值总内存，两边的中位数都是 3 MB。客户表只有三行，这么小的例子很难看出复制一张大表会占多少内存。那为什么左边两根柱子差这么多，右边却几乎一样高？

### 数据与来源

- [05　environment.json，L1–L16](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/environment.json#L1-L16)
- [05　status.tsv，L1–L3](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/status.tsv#L1-L3)
- [05　comparison.tsv，L1–L7](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/comparison.tsv#L1-L7)
- [05　join-inputs.tsv，L1–L13](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/join-inputs.tsv#L1-L13)
- [05　README.md](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/README.md)
- [05　broadcast-analyze.txt，L52–L56](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/broadcast-analyze.txt#L52-L56)
- [05　partitioned-analyze.txt，L52–L56](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/partitioned-analyze.txt#L52-L56)

## 06-04　为什么 Shuffle 大幅减少，耗时中位数只低了 3.24%？

**时间**　38:50–40:00，用时 1:10。

**核心信息**　数据规模小、查询还包含其他工作，且各策略只有三轮。根据 Build 大小、内存余量和统计信息选择策略，再用实际计划和运行记录核查。

**口语版**　少搬了多少数据和少等了多久，要分开看。

**页面正文与证据**

数据量的相对差距很大，绝对差只有 128.59 kB。端到端耗时还包括读表、任务调度、Join、聚合、排序和结果返回。当前数据不足以把 6.46 ms 归因于其中某一个环节。

| 正式轮次 | BROADCAST | PARTITIONED | 本轮耗时较短 |
| --- | ---: | ---: | --- |
| 1 | 213.78 ms | 199.55 ms | PARTITIONED |
| 2 | 193.09 ms | 182.19 ms | PARTITIONED |
| 3 | 190.53 ms | 208.36 ms | BROADCAST |

三轮的相对快慢发生了变化。节点峰值总内存也有波动，广播三轮为 3.00、3.00、3.66 MB，分区三轮为 3.66、3.00、3.00 MB。相同的中位数无法代表所有规模下相同的内存开销。

| 场景 | 选择建议 |
| --- | --- |
| 过滤后的 Build 侧小，每个节点都能容纳整张哈希表 | 可考虑 BROADCAST，减少大侧远程重分区 |
| Build 侧大，逐节点复制的通信或内存代价高 | 可考虑 PARTITIONED，让节点分别承担一部分数据 |
| 统计信息不足 | 核对优化器的计划和 Build 方向，必要时以相同 SQL 实测两种策略 |

没有任何一种 Join 分布策略在所有场景下都最优。优化器需要结合数据规模、统计信息、内存余量和网络通信成本来选择。

**图表**　左侧解释绝对差和逐轮波动，右侧为三种场景的策略选择表。 [PPT 第 4 页](preview/06-join-comparison.pptx)

### 逐页讲稿

把百分比换成绝对量就好理解了。原表一万五千行，日期筛完剩八千多行。两种策略的 Shuffle 数据量只差 128.59 kB。

整条查询还要读表、调度任务、做 Join、聚合、排序，最后把结果传回来。即使交换量降了很多，这些工作仍然要做。

再拆开三轮看，前两轮是分区更快，第三轮才是广播更快。只凭三轮的中位数，我们还不能说广播能稳定加速。

实际选型时，客户表小、每台机器内存都够，可以考虑广播。表变大了，复制代价高，就考虑分区。碰到前面讲过的统计信息缺失，还要核对优化器选的计划，必要时实测两种方案。

因此，Join 策略的选择不能只看某一个指标，而要结合数据规模、统计信息和系统资源综合判断。

### 数据与来源

- [05　environment.json，L1–L16](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/environment.json#L1-L16)
- [05　comparison.tsv，L1–L7](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/comparison.tsv#L1-L7)
- [05　plan.txt，L1–L60](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/plan.txt#L1-L60)
- [05　broadcast-analyze.txt，L38–L78](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/broadcast-analyze.txt#L38-L78)
- [05　partitioned-analyze.txt，L38–L88](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/partitioned-analyze.txt#L38-L88)
- [03　slides.md](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/c0c4c5b3080a92638055802a221ab24bbee60c9a/work/03/slides.md)
- [orders-by-group.sql](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/df37e6fc87c9fb652604251f85a30762088cbea0/demo/orders-by-group.sql)
