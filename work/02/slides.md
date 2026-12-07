# 02 · 架构与读数据（05:00–11:00）

接 01 的问题：从 1995 年起，零售客户和企业客户各下了多少单？三页依次讲谁负责、去哪找、怎么分活。共用 [订单统计 SQL](../../demo/orders-by-group.sql) 和 [客户分组数据](../../demo/customers.sql)。

## 02-01 · 一条 SQL 交给谁处理？

**预计时间** 05:00–07:00（2 分钟）

**页面正文**

- 客户端把 SQL 发给 Coordinator，随后从 Coordinator 取回结果。
- Coordinator 解析 SQL、制定执行计划，并把任务调度给 Worker。
- Worker 执行扫描和计算任务。订单由 TPC-H Connector 生成，客户分组通过 PostgreSQL Connector 读取。

**图或证据** [架构示意图](architecture.svg)。图中一个 Coordinator 和两个 Worker 对应仓库的 Compose 配置，箭头表示职责和逻辑流向。

**口语版** 一位同学接题并分工，两位同学按分工查账、做计算，提问的人从接题的同学那里拿答案。

**讲稿** 先回到上一页的问题。我们只在客户端提交一次 SQL，就能问到订单和客户分组。先看图最左边：客户端把问题交给 Coordinator。它读懂 SQL，查明涉及哪些表，制定计划，再把任务分派给 Worker。图中有两个 Worker，分别执行分到的任务。看右边两条路径，订单来自内置的 TPC-H 生成器，客户编号和分组来自 PostgreSQL 中的一张表。执行任务时，Worker 可以扫描输入、筛选记录、按客户编号配对和计数。最终客户端通过 Coordinator 取结果。先把这张图看成分工图，稍后再看实际计划里每一步怎么安排。

**来源** [Presto 概念](https://prestodb.io/docs/current/overview/concepts.html) · [Compose 拓扑](../../compose.yaml) · [Coordinator 配置](../../demo/coordinator.properties)

## 02-02 · SQL 怎么找到两张表？

**预计时间** 07:00–09:00（2 分钟）

**页面正文** 三段表名按 `Catalog.Schema.Table` 读取。

| SQL 里的表 | Catalog（入口） | Connector（接入方式） | 数据怎么来 |
| --- | --- | --- | --- |
| `tpch.tiny.orders` | `tpch` | `tpch` | 按 `tiny` 规模即时生成模拟订单 |
| `pg.public.customer_groups` | `pg` | `postgresql` | 通过 JDBC 在 `demo` 数据库的 `public` schema 中读取客户分组 |

**图或证据** 投影时标出两条表名的第一段，再指向 [tpch.properties](../../demo/catalog/tpch.properties) 和 [pg.properties](../../demo/catalog/pg.properties) 的文件名与 `connector.name`。

**口语版** Catalog 像入口的门牌，Connector 像按这个入口的规矩取数据的向导。

**讲稿** 对照 SQL 的 FROM 和 JOIN，从左到右拆开两个表名。第一段是入口，第二段是在入口下找哪组表，第三段才是具体表名。这里容易混淆的是 `pg` 和 `postgresql`。我们把文件叫 `pg.properties`，所以 SQL 用 `pg`；文件里选的是 `postgresql` Connector，负责与 PostgreSQL 通信。JDBC 地址中的 `demo` 是 PostgreSQL 数据库名，SQL 里的 `public` 是这个库里的 schema。另一边，`tpch.properties` 也指定了 Connector，只是它的入口和 Connector 恰好同名。查 `tiny.orders` 时，它按固定规则生成订单。两张表以各自的方式提供记录，之后就可以用共同的客户编号把订单和分组连起来。

**来源** [TPC-H Connector](https://prestodb.io/docs/current/connector/tpch.html) · [PostgreSQL Connector](https://www.prestodb.io/docs/current/connector/postgresql.html) · [本组 SQL](../../demo/orders-by-group.sql)

## 02-03 · Worker 领到的读取工作是什么？

**预计时间** 09:00–11:00（2 分钟，含交给 03）

**页面正文**

- Split 是一次源表扫描中可调度的读取单元。Connector 提供 Split，Coordinator 调度，Worker 执行。
- TPC-H 的扫描可以拆成多个 Split。Worker 按分配到的份额生成订单；分组表则通过 PostgreSQL Connector 读取。
- 两路数据进入同一条执行计划。接下来追踪日期过滤、客户编号 Join 和按组计数。

**图或证据** 用三格箭头标「示意」：`Connector 提供读取单元 → Coordinator 调度 → Worker 按单元读取`。用 [独立读表核验](read-check.md) 说明 05 会怎样检查两个入口。

**口语版** Split 像一张查账工单，写清这一份要读什么，领到工单的人负责取回这一份记录。

**讲稿** 能找到表以后，还要决定具体怎么读。可以想象 Coordinator 收到的是一批查账工单。以 TPC-H 订单为例，Connector 把扫描工作分成多个 Split，Worker 按发给自己的 Split 生成相应份额的订单。另一边，Worker 根据 PostgreSQL Connector 的读取任务，通过 JDBC 向数据库取分组记录。两边的读取方式不同，份数也由各自的 Connector 和扫描决定。05 演示时会先分别查两张表，比如确认分组表有客户 1、2 和 4，再查看这几个客户从 1995 年起的订单计数。眼下图上看到的是读取怎么分工。接下来请 03 回到同一条 SQL，带大家在执行计划里找出两路扫描、日期过滤、Join 和聚合。

**来源** [Presto 概念](https://prestodb.io/docs/current/overview/concepts.html) · [Connector Split 接口说明](https://prestodb.io/docs/current/develop/connectors.html) · [独立读表脚本](../../demo/run.sh)
