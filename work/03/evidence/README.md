# 03 · 计划原始输出

**运行环境** 仓库提交 `df37e6f`，镜像 `prestodb/presto:0.298.1`，节点版本 `0.298.1-9e1b45f`。1 个 Coordinator（`node-scheduler.include-coordinator=false`）、2 个 Worker，状态都是 `active`。PostgreSQL 16 和它们在同一台 Linux 机器上，用 Docker Compose 启动。采集日期 2026-12-11。

我这台机器的 8080 端口被别的程序占了，所以把 Coordinator 映射到宿主机的 `127.0.0.1:18080`，用的是一个没放进仓库的本地覆盖文件。容器内的端口、Catalog 和 SQL 都没改，`presto-cli` 在容器里连的还是 8080，计划不受影响。

| 文件 | 命令 | 用途 |
| --- | --- | --- |
| [plan-distributed.txt](plan-distributed.txt) | `bash demo/run.sh plan`（默认 `join_distribution_type=AUTOMATIC`） | 03 讲的计划，也交给 04 |
| [plan-logical.txt](plan-logical.txt) | `EXPLAIN (TYPE LOGICAL)` + 共用 SQL | 03-01 的计划树 |
| [plan-analyze-default.txt](plan-analyze-default.txt) | `EXPLAIN ANALYZE` + 共用 SQL（默认设置） | 核对 Fragment 3 只有 1 个 Task，以及 build、probe 两边的实际行数 |
| [plan-analyze-BROADCAST.txt](plan-analyze-BROADCAST.txt) | `--session join_distribution_type=BROADCAST` 下的 `EXPLAIN ANALYZE` | 核对手动广播时 Join 在 2 个 Task 里做、build 侧只有客户表。只跑了一次，不能比耗时 |
| [plan-distributed-BROADCAST.txt](plan-distributed-BROADCAST.txt) | `--session join_distribution_type=BROADCAST` 下的 `EXPLAIN (TYPE DISTRIBUTED)` | 给 06 |
| [plan-distributed-PARTITIONED.txt](plan-distributed-PARTITIONED.txt) | `--session join_distribution_type=PARTITIONED` 下的 `EXPLAIN (TYPE DISTRIBUTED)` | 给 06 |
| [plan-distributed.dot](plan-distributed.dot) | `EXPLAIN (TYPE DISTRIBUTED, FORMAT GRAPHVIZ)` | Graphviz 格式，备用 |

输出是 presto-cli 默认的 CSV 格式，整段计划外面包着一对双引号，里面的双引号写成了 `""`，没有改动。

复现命令（在仓库根目录、集群已启动时执行）：

```bash
q=$(cat demo/orders-by-group.sql)
bash demo/run.sh plan > work/03/evidence/plan-distributed.txt
docker compose exec -T coordinator presto-cli --execute "EXPLAIN (TYPE LOGICAL) $q"
docker compose exec -T coordinator presto-cli --execute "EXPLAIN ANALYZE $q"
for s in BROADCAST PARTITIONED; do
  docker compose exec -T coordinator presto-cli --session join_distribution_type=$s \
    --execute "EXPLAIN (TYPE DISTRIBUTED) $q"
done
docker compose exec -T coordinator presto-cli --execute "SHOW STATS FOR pg.public.customer_groups"
```

**其他记录**

- `bash demo/run.sh plan` 连跑 3 次，Fragment 划分、`Distribution: REPLICATED` 和各 Fragment 的输出分区都一样。PlanNodeId 每次可能不同，不要拿它当标识。
- 同一环境下查询结果是 `enterprise 21`、`retail 11`，和 01 算的一样。
- `SHOW STATS FOR pg.public.customer_groups` 各列都是空的，`tpch.tiny.orders` 有 15,000 行等统计。03-03 的解释就是根据这一点。
