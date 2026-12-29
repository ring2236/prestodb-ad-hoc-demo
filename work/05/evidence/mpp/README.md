# 05　PrestoDB 并行聚合实验

**[第 5 章合稿正文](../../report/chapter.md) · [实验图](results/main/mpp.png) · [汇总数据](results/main/summary.csv)**

在同一台主机上将 Worker 从 1 个增至 8 个，1.5 亿行订单的聚合耗时中位数从 **35.58 秒降至 11.49 秒**，加速 **3.10 倍**。单个 Worker 的 CPU 和内存配额固定，集群总配额随节点数增加。

原始订单由 PrestoDB 0.298.1 的 TPC-H 连接器生成，按订单键、客户键、日期、订单状态、金额五列写入 Parquet。每个规模只写一次。正式测量只读取同一批文件，写表、校验和预热均在计时之外。

## 结果和实验记录

| 文件 | 用途 |
|---|---|
| [第 5 章](第5章-并行性能实验.md) | 可用于小组报告的实验方法、结果与限制 |
| [主图](results/main/mpp.png) 和 [矢量图](results/main/mpp.svg) | 上排是各档耗时范围及中位数，下排是加速比 |
| [汇总表](results/main/summary.csv) | 各组中位数、最小值、最大值、扫描速率、CPU 及负载分布 |
| [全部轮次](results/main/queries.csv)、[分节点扫描](results/main/scan_by_worker.csv)、[各容器 CPU](results/main/cpu_by_container.csv) | 按 queryId 追踪。只对 phase=run 的记录计算正式统计 |
| [结果校验](results/main/answers.csv) 和 [扫描阶段的算子](results/main/leaf_operators.csv) | 每档三种订单状态对应的精确计数和金额，以及从扫描到局部聚合的逐轮数据 |
| [表文件清单](data/build/) | 各档建表的 SQL、文件字节数、回读结果、建表行数 |
| [1、2、4 个 Worker](data/main/)、[8 个 Worker](data/extra8/) | 节点配置、计划文本、查询与统计快照。分布式计划和计时使用不同查询 ID |

进入本目录，用 `python analyze.py` 复核 84 份查询快照、重建结果表，再运行 `python plot.py` 可重新制图。仓库不含约 1.86 GB 的 Parquet 表文件，可用下方步骤重建。05 无需 PostgreSQL、名单或其他章节的运行结果。

[最终聚合任务记录](final_aggregation.csv) 摘自 1.5 亿行、8 个 Worker 的五轮正式查询，按任务列出输入和输出行数。每轮有 3 个任务各接收 17 行小计。

## 如何核对第 5 章的示例

在几张 CSV 中筛选 `queryId=20261216_123108_00026_rijfe`。这是 8 个 Worker 跑 SF100 的第 5 次正式查询，耗时 11.49 秒。下列 SQL 来自[该轮快照摘录](data/extra8/raw/20261216_123108_00026_rijfe.json.gz)的 `info.query`。

```sql
SELECT orderstatus, count(*) AS order_count,
       sum(CAST(totalprice AS DECIMAL(18,2))) AS amount
FROM hive.mpp05.orders_sf100
WHERE orderdate >= DATE '1995-01-01'
GROUP BY orderstatus;
```

- `queries.csv` 中 `assigned_workers` 表示有 Split 的节点数，`active_workers` 表示输入行数大于零的节点数。本轮分别为 8 和 7。
- 在 `scan_by_worker.csv` 中保留 `scan_rows > 0` 的节点，`ms_before_last_leaf_end` 最大值为 8,401 ms。节点 `dc032d22cf45` 读入 35,826,856 行并最后完成。
- `leaf_operators.csv` 中局部聚合的输入为 81,677,302 行，输出为 51 行。全查询的 `shuffledPositions` 为 54，包含最终汇总输出的 3 行。

[query.sql](query.sql) 是 SQL 模板，正式实验由 `run.py` 将表名替换为对应规模的 Parquet 表。

## 在 Linux 上重跑

在一份干净的实验目录下运行，要求 Docker Compose v2、cgroup v2、Python 3.10 或以上，以及本地镜像 `prestodb/presto:0.298.1`。需预留至少 5 GiB 磁盘空间和足够的空闲 CPU、内存。512 是 CPU 相对权重，每个容器的硬上限为 1 个逻辑 CPU 配额、2 GiB 内存，JVM 堆为 1,280 MiB。

从本目录开始，先建立独立目录，仅复制配置和采集脚本，避免覆盖已测结果。

```bash
workdir=$(mktemp -d "$HOME/presto05-replay.XXXXXXXX")
cp -r compose.yaml config engine.py prepare.py run.py query.sql analyze.py plot.py "$workdir/"
cd "$workdir"
export COMPOSE_PROJECT_NAME="presto05mpp-replay-$(date +%s)"
mkdir warehouse stage
docker compose up -d --scale worker=4
python3 -u prepare.py 1 10 100
python3 -u run.py --workers 1 2 4 --scales 1 10 100 --rounds 5 --label main
python3 -u run.py --workers 8 --scales 1 10 100 --rounds 5 --label extra8
docker compose down
python3 analyze.py
python3 plot.py
```

- 先确认三档均打印 `Readback` 且行数正确再做计时。若重跑，数据文件布局可能变化。每次完整实验都要让各 Worker 数量读取同一批文件。
- `run.py` 只管理上述独立项目。切换 Worker 数时会重建该项目的容器。可通过 `QUERY_TIMEOUT` 设置单次查询的应用层超时秒数，默认 1800。请勿并发启动两个占用同一项目的采集进程。
- 参数 `--source tpch` 改用按需生成的订单，适合单独核对源表。该模式把生成开销计入耗时，与读取 Parquet 分开报告。
- 本次 1、2、4 个 Worker 于上午连续采集，8 个 Worker 于同日晚间补测，沿用相同的 Parquet 表。查询时间为 UTC。旧演示的 Join 采集脚本保持原样，独立的 `compose.yaml` 和 `run.py` 用于本章实验。
- `analyze.py` 仅使用 Python 标准库。画图另需 Matplotlib、NumPy 及中文字体。在本目录中执行分析和制图即可复核现有数据，无需 SSH 或 Docker。
- 环境文件的 `sql` 是原始查询模板。每次实际执行的 SQL 以对应的 `raw/<queryId>.json.gz` 中 `info.query` 为准。仓库中仅保留复核用的查询字段、源阶段任务统计和 CPU 采样，已去除容器网络地址及其余会话信息。

## 指标口径

以 Presto 的 `queryStats.elapsedTime` 为计时依据，客户端耗时 `client_ms` 另列。累计 CPU 时间可以超过实际经过时间。Worker 配额利用率按查询窗口内各 Worker 容器 cgroup 的 CPU 时间增量之和除以客户端经过时间和 Worker 数计算，包含 JVM 后台工作。短查询受 CPU 配额周期影响，偶尔会略高于 100%。宿主机其他任务占用是从系统采样扣除实验容器的近似值，存在采样误差。

每轮先核对所有扫描任务的输入行数之和，再对齐三个订单状态的订单数与总金额。上层阶段包含收到的局部小计，不加入源表行数。加速比按同规模单 Worker 的耗时中位数除以相应配置的中位数计算。图中范围是五次观测的最小值到最大值。

`scan_by_worker.csv` 按 Presto 节点 ID 汇总源表扫描行数、扫描阶段的任务 CPU 毫秒数及各节点比最后一个扫描任务提前完成的毫秒数。按节点统计的是源阶段任务，含过滤、局部聚合和输出。`cpu_by_container.csv` 按 Compose 容器名给出整条查询期间的配额利用率。两张表的节点标识不同，勿按行序对应。扫描速率按总输入行数除以整条查询耗时计算，单位为百万行每秒。

## 参考

- PrestoDB 的 [Hive 文件型元数据配置](https://prestodb.io/docs/current/installation/deployment.html)和 [TPC-H 连接器](https://prestodb.io/docs/current/connector/tpch.html)分别用于落盘和生成数据。
- 统计字段参照 [QueryStats.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/QueryStats.java) 与 [TaskStats.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/TaskStats.java)。
- 制图参考 [Scientific Agent Skills](https://doi.org/10.48550/arXiv.2609.00065) 的 Matplotlib 工作流程。所有实测值均来自本组查询记录。
