# 第 2 章　系统架构与数据访问

## 2.1　存算分离与节点分工

统计不同客户群体的订单量时，订单可能保存在对象存储中，客户名单则由关系数据库维护。PrestoDB 将计算与持久化存储分开，两张表仍由各自的数据源管理。两边配置好连接器后，分析人员就能用一条 SQL 按客户编号关联两表。名单更新后，新查询可按最新可见的分组重新统计，省去了事先合库的步骤。

客户端把 SQL 交给协调节点（Coordinator）。协调节点解析表名、生成分布式计划，并向工作节点（Worker）派发任务。图 2-1 中的虚线表示请求与调度指令，实线表示数据流。Worker 直接从数据源读取所需的列，执行过滤、连接或聚合。不同节点上的记录需要汇合时，Worker 之间交换中间结果，客户端最终从协调节点取回结果。[1]

![查询调度与数据流](architecture.png)

图 2-1　PrestoDB 跨源查询架构示意。图中仅示意一次分工，节点与数据源无固定绑定。

## 2.2　连接器如何划分读取任务

完整表名由 Catalog、Schema 和表名组成。引擎先用 Catalog 找到配置好的连接器（Connector），再通过服务提供者接口（SPI）获取表结构与列类型。不同连接器负责将源端类型映射为 PrestoDB 类型，并列举本次扫描的读取单元（Split）。一个 Split 描述读什么、从哪里读。例如，文件路径和偏移量可以指明一段待读的数据。调度器把这些描述分给 Worker，Worker 调用对应连接器读取数据，交给后续算子处理。[2]

一个 Worker 可以处理多个 Split。以 0.298.1 版为例，TPC-H 连接器把可用 Worker 数与每节点分片数相乘，得到 Split 总数，各节点据此生成不同的订单记录。[3]PostgreSQL 连接器沿用的 JDBC 实现对一次普通表扫描只生成一个 Split。[4]即使集群有四个 Worker，也只有一个能接到这个读取单元。若后续连接需要多个节点协作，引擎仍可按客户编号重新分发记录。扫描阶段能否并行，取决于连接器交出了多少份独立可读的工作。

[1]: https://trino.io/Presto_SQL_on_Everything.pdf#page=3
[2]: https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/connector/ConnectorManager.java#L458-L498
[3]: https://github.com/prestodb/presto/blob/0.298.1/presto-tpch/src/main/java/com/facebook/presto/tpch/TpchSplitManager.java#L54-L66
[4]: https://github.com/prestodb/presto/blob/0.298.1/presto-base-jdbc/src/main/java/com/facebook/presto/plugin/jdbc/BaseJdbcClient.java#L289-L300
