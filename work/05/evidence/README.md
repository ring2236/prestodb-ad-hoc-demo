# 05 · wg 实验记录

## 环境与结果

2026 年 12 月 8 日在 `wg` 上运行。使用 `prestodb/presto:0.298.1` 和 `postgres:16`，Presto 节点报告 `0.298.1-9e1b45f`。1 个 Coordinator 和 2 个 Worker，均为 `active`。TPC-H `tiny.orders` 全表为 15,000 行。源代码和运行版本见 [environment.json](environment.json)，节点记录见 [status.tsv](status.tsv)。

| 客户编号 | PostgreSQL 分组 | TPC-H 自 1995 年起的订单 |
| --- | --- | ---: |
| 1 | retail | 6 |
| 2 | retail | 5 |
| 4 | enterprise | 21 |

单表按组相加得到零售 11 单、企业 21 单，与跨源 SQL 一致。[读表原始 TSV](check.tsv) · [跨源结果原始 TSV](query.tsv) · [01 脚本复核](verify.txt)

## 交给 03 和 04 的默认计划

[EXPLAIN (TYPE DISTRIBUTED) 原文](plan.txt) 使用默认会话。Fragment 4 扫描 TPC-H 订单、执行日期过滤，并广播过滤后的订单列。Fragment 3 扫描 PostgreSQL 客户分组，通过 `RemoteSource[4]` 接订单，执行 Join 和部分聚合。Fragment 2 汇总，Fragment 1 和 0 处理排序与结果输出。Fragment 3 的 `InnerJoin [PlanNodeId 4]` 可用来衔接 Worker 执行。

默认计划的 PostgreSQL 估算行数显示 `?`。讲到广播哪一侧时，沿 `RemoteSource` 查对应 Fragment 的来源。下文固定策略的广播计划中，复制的是 PostgreSQL 分组表。

## 交给 06 的固定策略对照

同一套集群、同一 SQL。每种策略热身一次，再交替执行三轮，记录每个 SELECT 在 `/v1/query/{id}` 返回的统计字段。每轮两个 Worker 都完成了任务，Worker 1、2 按 `status.tsv` 中的 Worker 节点 ID 排序。两种策略结果均为零售 11、企业 21。[六次原始计数与统计字段](comparison.tsv)

| SELECT 指标，各取三次中位数 | BROADCAST | PARTITIONED |
| --- | ---: | ---: |
| 查询耗时 `elapsedTime` | 193.09 ms | 199.55 ms |
| 全查询 Shuffle 行数 `shuffledPositions` | 35 | 8,155 |
| 全查询 Shuffle 数据量 `shuffledDataSize` | 2.89 kB | 131.48 kB |
| 节点峰值总内存 `peakNodeTotalMemory` | 3.00 MB | 3.00 MB |

前两轮分区耗时较短，第三轮广播耗时较短。Shuffle 是引擎的全查询统计。节点峰值是节点级指标，表中保留原始单位。`peakUserMemoryReservation` 仍留在 TSV，分区三次都记录为 0 B，内存讲解使用表中的节点峰值字段。

每次 SELECT 的两侧输入都记录在 `join-inputs.tsv`，用 `queryId` 与耗时表逐条对应。两侧取自 Fragment 3 的同一个 Join（PlanNodeId 4）。订单一侧取 `LookupJoinOperator` 的输入，分组一侧取 `HashBuilderOperator` 的输入。保留算子统计的 `inputPositions` 和 `inputDataSizeInBytes`，字节数为整数。三轮中各策略的输入读数一致。[12 条逐轮 Join 输入](join-inputs.tsv)

| Join 输入算子 | BROADCAST | PARTITIONED |
| --- | ---: | ---: |
| `LookupJoinOperator`（订单） | 8,134 行 / 146,412 B | 8,134 行 / 146,412 B |
| `HashBuilderOperator`（客户分组） | 6 行 / 182 B | 3 行 / 91 B |

下表来自另外两次 `EXPLAIN ANALYZE` 的 Fragment 3，抄录对应 `RemoteSource` 的 `Output` 行数与字节数，供定位 Join 输入。广播策略的订单在同一 Fragment 扫描，日期过滤后的 8,134 行进入本地 Join 输入。两份计划各报告 32 行 Join 输出。

| 固定策略 | Join 分布 | Fragment 3 的订单远程输入 | Fragment 3 的客户分组远程输入 |
| --- | --- | --- | --- |
| [BROADCAST](broadcast-analyze.txt) | `REPLICATED` | 订单在本 Fragment 扫描 | `RemoteSource[4]`，6 行（182 B），源 Fragment 输出 3 行 |
| [PARTITIONED](partitioned-analyze.txt) | `PARTITIONED` | `RemoteSource[4]`，8,134 行（142.98 kB） | `RemoteSource[5]`，3 行（91 B） |

同样的 8,134 行在两种策略中都会进入 Join。分区计划先把这些订单从 Fragment 4 发到 Fragment 3，广播计划在 Fragment 3 内扫订单。演示数据流时看 `RemoteSource`，看同轮输入和耗时则用两份共享 `queryId` 的 TSV。

## 复跑命令

在仓库根目录按 [演示流程](../demo.md) 启动 Compose 项目，确认三个节点 active 后运行。采集到新目录，保留本次归档文件。

```bash
python3 work/05/capture.py --host wg --source-commit "$(git rev-parse HEAD)" --output "results/05-$(date -u +%Y%m%dT%H%M%SZ)"
```

采集脚本调用 `bash demo/run.sh status/check/query`，复用 01 的 TSV 核对脚本，通过 Coordinator 的 [Presto REST 协议](https://www.prestodb.io/docs/current/develop/client-protocol.html) 保存文本计划、强制策略结果、查询和 Join 输入统计。实测所用业务 SQL 和部署基线见 `environment.json` 的提交号。

离线投屏图由本目录的实测输出排版，三张按顺序对应 [检查节点和读表](01-read.png)、[跨源核对](02-result.png)、[运行计划](03-analyze.png)。
