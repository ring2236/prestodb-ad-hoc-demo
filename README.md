# PrestoDB 即席查询小组汇报

**给第一次听的人**：订单在一处，客户分组在另一处。老师临时问“从 1995 年起，零售客户和企业客户各下了多少单？”我们可以写一条 SQL，让 PrestoDB 去两边取数据、按客户编号对上，再数订单。这种根据眼前的问题临时发起的查询，就叫即席查询（ad hoc query）。

本项目沿着这条 SQL 讲解 PrestoDB 的分布式执行。实验用 TPC-H 生成的订单和 PostgreSQL 里的三条虚构客户分组。SQL 只统计有分组且日期符合条件的订单。部署包含 1 个 Coordinator、2 个 Worker 和 1 个 PostgreSQL。PrestoDB 固定为 0.298.1。 [Presto 概念](https://prestodb.io/docs/0.298.1/overview/concepts.html) · [TPC-H 连接器](https://prestodb.io/docs/0.298.1/connector/tpch.html) · [PostgreSQL 连接器](https://prestodb.io/docs/0.298.1/connector/postgresql.html)

## 40 分钟怎么讲

| 时间 | 技术内容 | 给第一次听的人怎么讲 |
| --- | --- | --- |
| 00–05 | 用订单问题引出即席查询、计算与存储分离、跨源 SQL | 订单表和分组表各在原处。我们临时想知道两类客户各下了多少单，就现场提问。 |
| 05–11 | Coordinator 拆解和派发任务，Worker 执行。Catalog 是 SQL 里的数据入口，Connector 提供接入方式，Split 是可调度的读入单元。 | 一个同学分活，几位同学分别查账。目录告诉他们去哪查，连接器负责和那边的系统打交道，每人领一段数据。 |
| 11–18 | 用真实的分布式计划讲扫描、日期过滤、Join、聚合和 Fragment 边界。 | 先找符合日期的订单，再按客户编号贴上分组，最后按组数一数。执行计划给出这几步如何分工和交接。 |
| 18–26 | 用同一张计划跟踪 Stage、Task、Driver、Operator。结合 Driver 源码解释 Page 在算子间的传递。 | 一个阶段可以同时开几条流水线。每条线上一站筛掉旧订单，下一站给订单配上客户分组，每次传一批记录。 |
| 26–34 | 演示两边读表、结果核对和 EXPLAIN ANALYZE。 | 先自己数一遍三位客户的订单，把同组加起来，再看引擎给出的总数是否对得上。 |
| 34–40 | 比较 BROADCAST 与 PARTITIONED，观察 Join 输入的交换量、内存和耗时。 | 一种办法是把客户名单复制给每位查账同学。另一种办法是按客户编号把名单和订单一起分派，让属于同一客户的记录在同一处碰头。 |

第 3、4、6 段共用同一条 SQL，交接时指向上一个人刚讲完的计划节点。PPT 每个技术主题配一句表中这种口语说明，图和数值用本组运行后的输出。源码只截取 Driver 中上下游算子交接 Page 的几行，并解释每一行在做什么。 [EXPLAIN](https://prestodb.io/docs/0.298.1/sql/explain.html) · [Driver 源码](https://github.com/prestodb/presto/blob/0.298.1/presto-main/src/main/java/com/facebook/presto/operator/Driver.java) · [Join 策略](https://prestodb.io/docs/0.298.1/admin/properties.html#join-distribution-type)

## 六人分工与课前交付

| 组员 | 上台时间 | 课前负责 | 交给全组的材料 |
| --- | --- | --- | --- |
| 1 号 | 00–05 | 定好订单问题、共用 SQL 和样例数据，按客户逐个数订单，再按分组手算结果。 | 开场页、共用 SQL、用于核对的手算结果。 |
| 2 号 | 05–11 | 配置 TPC-H 和 PostgreSQL 两个 Catalog，分别验证能读表。 | 两边的读表结果，以及标清请求和数据流向的架构图。 |
| 3 号 | 11–18 | 用共用 SQL 跑 `EXPLAIN (TYPE DISTRIBUTED)`，标出扫描、过滤、Join、聚合和 Fragment 边界。 | 一份标注过的真实执行计划，提前交给 4 号。 |
| 4 号 | 18–26 | 沿用 3 号的计划，选一个 Fragment 讲 Stage、Task、Driver 和 Operator。用 Driver 源码说明一批数据怎么交给下一步。 | 一张 Worker 执行图、两种 Join 的数据流示意图，以及带讲解的源码片段。 |
| 5 号 | 26–34 | 搭建并预跑环境，演示跨源查询，用 `EXPLAIN ANALYZE` 指出实际读了多少行、数据在哪一步交换。 | 可重复运行的演示步骤、实测输出和备用截图。 |
| 6 号 | 34–40 | 固定 SQL、数据和 Worker 数，只改 Join 分布策略。各预跑几次，核对结果一致，记录可观察的交换量和耗时。 | 两种策略的对照表，以及用客户名单解释广播内存开销的总结页。 |

先由 **1、2、5 号**一起跑通两个 Catalog 和共用 SQL，用手算结果核对。随后 **3 号**导出执行计划，**4 号**接着讲 Worker 如何执行，**6 号**沿用同一条 SQL 做对照。全组用同一个 PrestoDB 版本。先用单节点排练跨源查询和计划讲解，有条件再用两个 Worker 测节点之间的数据交换。

每人负责自己那段的 PPT 和上台讲解。每张技术页配一句外行能听懂的说明，排练时用同一份 SQL、结果和标注过的计划做交接。

## 跑演示

准备 Docker 和 Docker Compose v2。三个 Presto 进程各配置了 2 GiB Java 堆上限，Docker 虚拟机建议分配至少 8 GiB 内存。Windows 可以在 WSL 的 Bash 中运行以下命令。 [官方 Docker 指南](https://www.prestodb.io/docs/current/installation/deploy-docker.html)

```bash
docker compose up -d
docker compose logs coordinator
bash demo/run.sh status
bash demo/run.sh check
bash demo/run.sh query
bash demo/run.sh plan
bash demo/run.sh compare
```

- **status** 确认 1 个 Coordinator 和 2 个 Worker 都显示为 `active`。若仍在启动，等几十秒后再查。
- **check** 分开查两张表。把客户 1 和 2 的计数相加得到零售组，客户 4 的计数就是企业组。缺行表示该客户没有符合日期条件的订单。结果只显示有匹配订单的组。
- **query** 给出两边配对后的统计结果。先用上一步的人工计数核对。
- **plan** 给出执行前的分工图。找表扫描、Join、聚合和片段间的数据交接。
- **compare** 在相同集群、SQL 和数据上，分别固定 Join 分布方式。每次先输出结果，再输出执行统计。核对结果一致，并在计划中确认 Join 输入侧确实使用了不同的分布方式。 [EXPLAIN ANALYZE](https://prestodb.io/docs/0.298.1/sql/explain-analyze.html)

课前先热身一轮，再轮流测两种策略，记录每轮运行时间、Join 输入附近的行数和字节数。表里的数据注明来自哪个算子或 Fragment。两种策略每轮各跑三次时可报告中位数。这个数据集适合看清数据流，小表上的耗时差异只能说明这次本地运行。现场保留查询结果和标注过的计划截图，方便直接切到离线讲解。

结束后运行 `docker compose down` 停掉实验容器。预跑日志可以放进本地 `results/`。

## 小组协作

请仓库所有者把组员的 GitHub 账号加入 Settings → Collaborators。接受邀请后，组员可以直接 push。并行改实验配置时各用自己的分支，合进主分支前先同步一次。PPT 可在同一个共享文档里做，仓库放 SQL、部署配置和可复用的讲解素材。 [GitHub 协作者权限](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/permission-levels-for-a-personal-account-repository)
