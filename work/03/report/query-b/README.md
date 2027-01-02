# 查询 B　局部聚合如何改变交换量

[查询 SQL](query.sql) 从 TPC-H SF10 订单中筛出 1995 年 1 月 1 日及以后的订单，按状态统计笔数和总金额。每笔金额先转为 `DECIMAL(18,2)` 再求和。单机 Docker 运行 PrestoDB 0.298.1，一个 Coordinator、两个 Worker，Coordinator 不参与扫描。每个容器限 2 个 CPU、4 GiB 内存，JVM 堆上限 2 GiB。详见[运行配置](limits.yaml)与[节点及会话默认值](raw/environment.json)。

## 对照结果

固定 SQL 与集群，只改变会话属性 `partial_aggregation_strategy`。每种策略执行一次正式查询，记录 [ALWAYS](raw/ALWAYS.json) 与 [NEVER](raw/NEVER.json) 的算子统计。两次都扫描 15,000,000 行，合计命中 8,166,238 单。F、O、P 三组的笔数和总金额逐组一致。

| 策略与分布式计划 | Fragment 2 输出 | Fragment 1 接收行数 | 接收字节数 |
| --- | --- | ---: | ---: |
| [ALWAYS](raw/ALWAYS-DISTRIBUTED.txt) | 局部聚合状态 | 12 | 636 |
| [NEVER](raw/NEVER-DISTRIBUTED.txt) | 过滤后的明细 | 8,166,238 | 195,989,712 |

[汇总表](raw/exchange.csv)取 Fragment 1 中 `ExchangeOperator` 的 `inputPositions` 和 `inputDataSizeInBytes`，与 Fragment 2 分区输出算子的输出逐项核对。字节数表示算子接收的数据量，不能等同于网卡流量。两项查询还各有 3 行、96 字节结果从 Fragment 1 汇入 Fragment 0，因此全查询的 `shuffledPositions` 比表中行数多 3。局部聚合输出行数会受并行实例数等因素影响。本实验只比较交换量，不推算加速比。

## 离线核验与复现

在仓库根目录执行 `python3 work/03/report/query-b/verify.py` 即可离线核对两份分布式计划、算子间行数与字节数、汇总表及查询结果。

如需重新采集，在仓库根目录使用 Bash 和 Docker Compose。等节点查询显示一个 Coordinator 和两个 Worker 均为 active 后，再执行采集。输出目录按时间命名，保留原始记录。

```bash
dir=work/03/report/query-b
cluster=(docker compose -p presto03verify -f compose.yaml -f work/05/compose.wg.yaml -f "$dir/limits.yaml")
"${cluster[@]}" up -d --no-deps coordinator worker
"${cluster[@]}" exec -T coordinator presto-cli --execute 'SELECT coordinator, node_version, state FROM system.runtime.nodes'
port=$("${cluster[@]}" port coordinator 8080)
out="results/query-b-$(date +%Y%m%d-%H%M%S)"
python3 "$dir/measure.py" "${port##*:}" "$out"
python3 "$dir/verify.py" "$out"
"${cluster[@]}" down
```
