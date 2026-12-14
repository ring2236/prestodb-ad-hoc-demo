# 01 · 订单结果核对

## 查询口径

- 订单来自 `tpch.tiny.orders`。日期条件是 `orderdate >= DATE '1995-01-01'`，含当天。
- 分组来自 `pg.public.customer_groups`。预期分组为 1 和 2 属于 `retail`，4 属于 `enterprise`。`customers.sql` 中 `custkey` 是主键，每个客户只匹配一个分组。
- 查询是内连接，统计匹配的订单行数。缺分组的客户排除。有分组的客户若没有合格订单，该客户的单独计数按 0 处理。整个分组若没有合格订单，原查询结果中没有该分组行。

## 从两张表分别核算

1. 用 `bash demo/run.sh status` 确认节点记录和状态，保留版本、代码提交和运行命令。
2. 用 `bash demo/run.sh check` 分别读取客户分组和各客户计数，逐行确认 1、2、4 的分组，再记录客户 1、2、4 的订单数。其中第一份输出来自 PostgreSQL，第二份来自 TPC-H 订单。
3. 从单表结果算出 `retail = n₁ + n₂`、`enterprise = n₄`，按上面的缺行规则组成预期结果。
4. 用 `bash demo/run.sh query` 执行跨源 SQL，逐组比对分组名称和订单数。若有差异，先核对日期是否含当天，接着检查名单、连接键和分组。
5. 复核归档时用同一份实验的单表与跨源输出，再与每轮查询逐组比对。

## 用脚本复核

在仓库根目录执行以下命令，或把最后一行中的两个路径替换为 05 已发布的原始 TSV。使用 Python 3 标准库。已有输出可离线复核。

```bash
mkdir -p results
bash demo/run.sh check > results/check.tsv &&
    bash demo/run.sh query > results/query.tsv &&
    python3 work/01/verify-results.py results/check.tsv results/query.tsv
```

`check` 先输出客户分组，再输出各客户的订单数。`query` 输出跨源查询的分组统计。两份文件都使用命令的原始标准输出，不添加列名或分隔行。脚本读入仓库的分组初始化 SQL 校验名单，按组累加单表计数，再逐组和跨源输出比对。遇到分组不符、重复计数或统计差异时会报错并返回非零退出码。

本地预跑的两份原始行采用同口径 TSV，可直接验证：

```bash
python3 work/01/verify-results.py work/01/evidence/local-check.tsv work/01/evidence/local-query.tsv
```

## 01 本地预跑

以小组仓库提交 `778b983` 为输入，使用 PrestoDB 0.298.1 发布包，节点报告版本为 `0.298.1-9e1b45f`。1 个 Coordinator、2 个 Worker 都是 active，PostgreSQL 16 在同机容器中运行。Presto 进程直接运行于同一台 Linux 主机，按仓库配置启用 TPC-H 和 PostgreSQL 两个 Catalog，调整了端口和 JVM 堆上限。SQL 经 Coordinator 的 HTTP 接口分别执行，按客户计数从两份单表输出汇总。

| 客户编号 | 分组表实测 | 日期条件后的单表订单数 |
| --- | --- | ---: |
| 1 | `retail` | 6 |
| 2 | `retail` | 5 |
| 4 | `enterprise` | 21 |

| 分组 | 单表核算 | 跨源 SQL 实测 |
| --- | --- | ---: |
| `enterprise` | 21 | 21 |
| `retail` | 6 + 5 = 11 | 11 |

原始计数与结果见 [单表读取 TSV](evidence/local-check.tsv) 和 [跨源查询 TSV](evidence/local-query.tsv)。两份 TSV 来自本地预跑的 Coordinator HTTP 接口，行格式与仓库命令一致。本地计数与下方正式实验结果一致。

## 05 正式实验复核

05 于 2026-12-08 使用 PrestoDB `0.298.1-9e1b45f` 和 PostgreSQL 16 采集数据。1 个 Coordinator 和 2 个 Worker 均为 active。01 于 2026-12-14 离线复核了此次归档。[环境](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/environment.json) · [节点](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/status.tsv)

在包含 [#5](https://github.com/ring2236/prestodb-ad-hoc-demo/pull/5) 的工作区执行下列命令。加上 `--compare` 后，脚本会读取 `query.tsv` 同目录的 `comparison.tsv` 和 `join-inputs.tsv`。

```bash
python3 work/01/verify-results.py --compare work/05/evidence/check.tsv work/05/evidence/query.tsv
```

客户 1、2、4 的订单数分别为 6、5、21。零售 6 + 5 = 11 单，企业 21 单，共 32 单。两组分别与跨源结果一致。[单表计数](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/check.tsv) · [跨源结果](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/query.tsv)

按 `queryId`、轮次及策略关联六次 SELECT 和十二条 Join 输入记录，每次均有两个 Worker 完成任务，结果均为零售 11 单、企业 21 单。[查询统计](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/comparison.tsv) · [Join 输入](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/join-inputs.tsv)

| 固定策略 | 三轮耗时中位数 | 每轮订单输入 | 每轮分组输入 |
| --- | ---: | ---: | ---: |
| BROADCAST | 193.09 ms | 8,134 行 | 6 行 |
| PARTITIONED | 199.55 ms | 8,134 行 | 3 行 |

两种策略各有三次测量，前两轮 PARTITIONED 较快，第三轮 BROADCAST 较快。中位数只描述本次采样，不能据此断言哪种策略总是更快。Join 输入行数按算子汇总，不能直接当作网络传输量。

`--compare` 按本次归档的两种策略、三轮和 Fragment 3 的 Join 节点 4 校验。分组结果从单表计数推导，算子类型与输入行数按下表的固定策略计划核对。重新采集后若节点编号或数据发生变化，需先对照新计划确认差异。

## 三份运行计划如何对照

03 的 [默认计划][plan03] 经 CSV 解码、去除首尾空白后与 05 的 [默认计划][plan05] 全文一致。下表取自三份 `EXPLAIN ANALYZE`，与六次计时 SELECT 分开采集。按 Fragment 3 的 `RemoteSource` 追溯输入，再看 Join 的左右两侧。三份计划的 Join 都输出 32 行。

| 会话设置及证据 | Fragment 3 的 Task 数 | Probe 输入 | Build 输入 | 数据流向 |
| --- | ---: | --- | --- | --- |
| [AUTOMATIC][auto] | 1 | 客户 3 行 | 订单 8,134 行 | Fragment 4 广播过滤后的订单，Fragment 3 扫描客户表 |
| [BROADCAST][broadcast] | 2 | 订单 8,134 行 | 客户 6 行 | Fragment 4 广播 3 行客户，每个接收 Task 各收到一份 |
| [PARTITIONED][partitioned] | 2 | 订单 8,134 行 | 客户 3 行 | Fragment 4、5 分别按 `custkey` 重分区订单和客户 |

前两份计划的 Join 都显示 `REPLICATED`，但广播对象不同。06 对比固定策略时应使用后两行。统计每轮输入和耗时要用相同的 `queryId`。

## 默认计划的 Fragment 3

[03 的交接记录][notes03]将两路 Join 输入初步推测为两条流水线。[04 的源码核对][notes04]补上了 `LocalExchange` 边界。按 PrestoDB 0.298.1 的本地执行计划，这个 Task 有 **两路 Join 输入、三条 Pipeline**。

| 流水线 | 操作 | 源码依据 |
| --- | --- | --- |
| 1 · 接收订单 | `RemoteSource[4] → LocalExchangeSink` | [写端单独注册 DriverFactory][sink] |
| 2 · 构建哈希表 | `LocalExchangeSource → HashBuilder` | [读端开启下游流水线][source]，[构建侧注册 DriverFactory][build] |
| 3 · 匹配与聚合 | 扫描客户表，查哈希表，投影、部分聚合后输出 | [主流水线追加输出算子][output] |

[默认并发度][config] 为 16。本例的 HASH 交换在未指定实例数时[读取会话并发度][concurrency]，并校验下游实例数与交换分区数一致。[运行记录][auto]显示 Build 共 8,134 行，平均 508.38 行。按 16 个 Build Driver 实例计算，8,134 ÷ 16 = 508.375，四舍五入后与记录吻合。该均值无法说明有多少线程在同一时刻运行。

## 交接与验收

- [ ] 03 更新 `plan-annotation.md` 的「给 04」，将两路输入和三条流水线分开描述。
- [ ] 04 更新 `driver-source-notes.md` 中的源码定位。对应版本读取并发度在 L3301，注册写端在 L3354，校验分区数在 L3367，返回读端在 L3370。保留 Driver 实例数与均值的推导，说明 508.38 是四舍五入后的近似值。
- [ ] 01 在相关 PR 合入后重新核对上述交接、证据链接及两条离线核验命令。若计划或输入数据发生变化，按新证据更新记录。

[plan03]: https://github.com/ring2236/prestodb-ad-hoc-demo/blob/c0c4c5b3080a92638055802a221ab24bbee60c9a/work/03/evidence/plan-distributed.txt
[plan05]: https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/plan.txt
[auto]: https://github.com/ring2236/prestodb-ad-hoc-demo/blob/c0c4c5b3080a92638055802a221ab24bbee60c9a/work/03/evidence/plan-analyze-default.txt#L38-L76
[broadcast]: https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/broadcast-analyze.txt#L38-L74
[partitioned]: https://github.com/ring2236/prestodb-ad-hoc-demo/blob/54a33e496cf7f165729943af0fae4886b5da37ef/work/05/evidence/partitioned-analyze.txt#L38-L67
[notes03]: https://github.com/ring2236/prestodb-ad-hoc-demo/blob/c0c4c5b3080a92638055802a221ab24bbee60c9a/work/03/plan-annotation.md#L46-L49
[notes04]: https://github.com/ring2236/prestodb-ad-hoc-demo/blob/d47e76efe333890e65c865436719857c9d076d72/work/04/driver-source-notes.md#L25-L45
[config]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/TaskManagerConfig.java#L79
[output]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L642-L655
[build]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L2525-L2550
[concurrency]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L3288-L3304
[sink]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L3348-L3361
[source]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L3363-L3371

[订单 SQL](../../demo/orders-by-group.sql) · [分组初始化](../../demo/customers.sql) · [仓库的同口径核查命令](../../demo/run.sh) · [PrestoDB 0.298.1 发布包](https://github.com/prestodb/presto/releases/tag/0.298.1)
