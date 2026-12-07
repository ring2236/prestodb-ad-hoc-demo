# 给 05 的独立读表核验

目标环境为仓库 Compose 的 PrestoDB 0.298.1，含 1 个 Coordinator、2 个 Worker 和 PostgreSQL。Coordinator 和 Worker 将同一目录 `demo/catalog/` 只读挂载至 `/opt/presto-server/etc/catalog`。

| Catalog 文件 | Connector | 表 | 运行约定 |
| --- | --- | --- | --- |
| [tpch.properties](../../demo/catalog/tpch.properties) | `tpch` | `tpch.tiny.orders` | `tiny` 规模，查询时生成订单 |
| [pg.properties](../../demo/catalog/pg.properties) | `postgresql` | `pg.public.customer_groups` | Compose 网络内的 `db:5432`，数据库和实验用户均为 `demo`，初始化表位于 `public` |

宿主机客户端访问 `127.0.0.1:8080`。下面的命令使用 Coordinator 容器里的 CLI。

```bash
docker compose up -d
bash demo/run.sh status
bash demo/run.sh check
docker compose exec -T coordinator presto-cli --output-format TSV \
  --execute 'SELECT count(*) FROM tpch.tiny.orders'
```

- `status` 核对三个 active 节点，且一个为 Coordinator。
- `check` 第一条 SQL 预期返回 `1 retail`、`2 retail`、`4 enterprise`，依据是 [初始化 SQL](../../demo/customers.sql)。
- `check` 第二条 SQL 输出客户 1、2、4 中满足日期条件的各客户订单数。有订单的客户各占一行，可与跨源查询交叉核对。独立的全表计数查询预期返回 `15000`，可直接验证订单表完整读取。该预期来自 [TPC-H tiny 规模表](https://prestodb.io/docs/current/connector/tpch.html)。
- 请将原始输出、Presto 版本和节点清单一起留在 `work/05/evidence/`。若任一读表失败，用下列相应命令单独复现并记录报错。

```bash
docker compose exec -T coordinator presto-cli --output-format TSV \
  --execute 'SELECT custkey, customer_group FROM pg.public.customer_groups ORDER BY custkey'
docker compose exec -T db psql -U demo -d demo -c 'TABLE public.customer_groups;'
docker compose logs coordinator worker db
```

PostgreSQL 容器内查询通过后，可用 Presto 查询错误和 Worker 日志检查 JDBC、Catalog 挂载与节点连通性。表缺失时先核对 PostgreSQL 初始化日志和当前数据库卷。连接器配置、Compose 服务名、端口、数据库或实验用户需要联动调整时，由 02 与 05 分别更新归属路径。
