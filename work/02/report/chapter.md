# 第 2 章　系统架构与数据访问

## 2.1　存算分离下的跨源查询

一份客户名单改动后，分析人员需要按新分组重新统计过去几年的订单。历史订单本身没有变化，变化的是每笔订单的分组归属。如果订单与名单分别由两个系统维护，怎样才能直接使用最新可见的名单，又不必为这次分析重新整理全部订单？

PrestoDB 将查询计算与数据的持久化管理分开。每个数据源维护自己的表结构和记录，PrestoDB 通过连接器（Connector）访问它们。连接器把统一的读表请求转换成相应数据源支持的操作。用户可以在同一条 SQL 中引用多个数据源，这种能力称为联邦查询。这样可以省去事先把两张表导入同一个库的步骤。执行时，选中的记录仍要从数据源进入计算节点，节点之间也可能需要传输中间结果。[^1]

![PrestoDB 集群的调度指令和数据流](architecture.png)

图 2-1　PrestoDB 跨源访问示意。虚线表示请求与指令，实线表示数据流。

图中的虚线从客户端开始。客户端将 SQL 交给协调节点（Coordinator）。协调节点通过连接器确认表和列，生成计划，向工作节点（Worker）分派读取任务。实线标出了读取路径。Worker 收到指令后直接与数据源交互，取得所需的记录，必要时与其他 Worker 交换数据。协调节点不必先接收两张完整的表再逐行转发。最后，客户端从协调节点取回查询结果。

图中的对象存储用于说明通用架构。实际实验中，订单由 TPC-H 连接器按指定规模即时生成，客户名单保存在 PostgreSQL。前者在 Worker 内生成记录，后者需要连接外部数据库。二者都能在 SQL 里表现为一张表，背后的读取过程却不同。

名单的更新时间会影响统计的含义。在小样例中，我们只把客户 1 从零售组改到企业组。提交修改后重跑原 SQL，该客户的 6 笔历史订单全部随之转组，总数仍为 32 单。[^2] 因此，这条查询回答的是“按当前名单回看历史”。如果要按下单时的身份统计，还需要保留分组的生效时间和历史版本。

## 2.2　从三段式表名到可比较的客户编号

本组用下列查询统计 1995 年元旦以来各组的订单量。订单侧有 1,500 万行，名单侧有 50 万名模拟客户。两侧都用 `custkey` 表示客户编号。要按这个编号匹配记录，引擎需要确定两张表各在哪里，以及两边的编号分别是什么类型。

```sql
SELECT c.customer_group, count(*) AS order_count
FROM tpch.sf10.orders AS o
JOIN pg.public.groups_500k AS c ON o.custkey = c.custkey
WHERE o.orderdate >= DATE '1995-01-01'
GROUP BY c.customer_group
ORDER BY c.customer_group;
```

**三段式表名**依次给出目录（Catalog）、模式（Schema）和表名。在本次静态配置中，PrestoDB 启动时读取配置文件，用文件名去掉扩展名作为目录名，用文件中的 `connector.name` 选择连接器实现。比如 `pg.properties` 注册的目录名是 `pg`，连接器实现是 `postgresql`，目标数据库则由连接地址指定。因此，SQL 里出现的 `pg` 无须和数据库同名。[^3]

同一个连接器可以对应多个目录。实验将 TPC-H 注册为 `tpch` 和 `tpch1`，只改变每个节点生成的分片数。把 `tpch.sf1.orders` 的首段换成 `tpch1`，数据规模保持不变。反过来，保留首段，把 `sf1` 换成 `sf10`，连接器会根据模式名改变生成规模。PostgreSQL 的 `public` 则指数据库内实际存在的模式。[^4]

确定目录后，PrestoDB 通过**服务提供者接口（SPI）**向连接器查询元数据。连接器返回表句柄和列句柄，也就是后续读取时用来指明具体表和列的标识。TPC-H 的表句柄带有表名及规模因子。PostgreSQL 连接器通过 Java 数据库连接接口（JDBC）获取源端列名和类型，再把支持的类型映射成引擎可以处理的类型。[^5]

在本次执行计划中，PostgreSQL 的客户编号显示为源类型 `int8`，映射后为 `bigint`，与订单侧的客户编号一致。这样两侧编号就可以按整数比较。分组列则保留为 `varchar(20)`。至于同一个编号是否代表同一位客户，仍需由数据提供者保证。[^6]

本次实验把客户编号设为名单的主键，保证一笔订单最多匹配一条名单记录。如果名单允许同一编号出现两次，即便两条记录的分组完全一样，该客户的每笔订单也会被计两次。相反，名单外的客户不会进入这次内连接的统计。因此，查询结果只描述这份名单覆盖的订单。

还可以从列清单看出查询实际需要什么。输出只有客户分组和订单数，扫描订单表时却必须取得客户编号和下单日期。前者用于匹配，后者用于判断日期条件。订单金额与这两个判断均无关，因此没有出现在扫描列中。

## 2.3　连接器怎样决定一次扫描能分给几个节点

表和列确定后，协调节点还需要知道哪些读取工作可以独立进行。PrestoDB 把可分派的读取单元称为 Split。一个 Split 包含定位数据所需的信息。例如，读文件时可以用路径和偏移范围描述一段内容。调度器只需知道有哪些单元可以分派，具体如何取得其中的记录由连接器实现。

在 PrestoDB 0.298.1 中，**TPC-H 连接器按份生成记录**。它先取得可用 Worker 列表，再将节点数乘以每节点配置的 Split 数。每份描述中都有分片编号和总份数。Worker 收到描述后，将规模因子、分片编号和总份数交给生成器。这样，各节点可以分别生成自己负责的记录，无需先生成一整张订单表再把它切开。[^7]

**PostgreSQL 连接器沿用 JDBC 基类的切分逻辑**。对于本实验的一次普通表扫描，基类把库名、模式名、表名及取值约束装入一个 `JdbcSplit`，返回的集合中只有这一项。即使有四个空闲 Worker，调度器也只有一份可派发的读取工作。其他节点仍然可以参与后续计算。[^8]

为排除行数与列值差异，我们将 SF1 的 150 万条订单的订单号和客户号复制到 PostgreSQL，在同一台机器上启动四个 Worker，分别计算行数和两列之和。三种配置的结果均一致。这份副本仅用于读取对照，第 2.2 节的跨源查询直接引用两个原始来源。

表 2-1　固定四个 Worker 后，读取单元与实际参与扫描的节点数

| 读取入口 | 每节点分片设置 | 读取单元总数 | 实际读取节点 | 各读取节点输入 |
|---|---:|---:|---:|---:|
| tpch.sf1.orders | 4 | 16 | 4 | 各 375,000 行 |
| tpch1.sf1.orders | 1 | 4 | 4 | 各 375,000 行 |
| pg.public.orders_sf1 | 不适用 | 1 | 1 | 1,500,000 行 |

注　每组预热三次、正式测量五次。按扫描流水线统计读取单元，仅计实际读到记录的节点。[^9]

对于一次无重试、每份只读一次的表扫描，若有 W 个可用节点、S 个非空 Split，实际读到数据的节点最多有 min(W, S) 个。表 2-1 的前两行都先达到四个节点的上限。第三行受单个 Split 限制，五轮中接手读取的节点有变化，每轮却只有一个节点读到记录。

**怎样从实测记录中核对分片数？** 表中第一种配置的首轮查询显示 `totalSplits = 33`。这个计数覆盖了整条查询。沿执行记录找到包含表扫描算子的输入流水线，可以看到四个节点各完成 4 个读取单元，合计 16 个。其余 17 个来自下游的数据交换和汇总。核对连接器的切分结果时，统计范围必须限定到源端扫描。[^10]

## 2.4　从分批取数到源端实际扫描量

**同一份读取任务可以分批取数**。 Worker 取得数据库连接后，按列清单和筛选条件构造查询，再通过结果集逐步取出记录。该版本的 PostgreSQL 连接器关闭自动提交，并调用 `setFetchSize(1000)`。满足游标读取条件时，驱动可按每批 1,000 行分次获取结果。批量控制同一次查询如何分批交付数据，Split 数量决定有多少份读取工作能单独调度。把批量设成 1,000，不会把 150 万行自动变成 1,500 份任务。[^11]

如果希望四个节点都能读取同一张表，可以显式写出四个独立的扫描请求。我们在原订单副本上，以订单号 150 万、300 万和 450 万为界，划出四个互不重叠的范围，再用 `UNION ALL` 合并。每个分支都对应一次表扫描，各有一个 Split。四个 Worker 因此都能读到记录，四段合计仍为 150 万行。

以第二段为例，订单号要大于等于 150 万且小于 300 万。PrestoDB 的扫描布局中保留了这两个边界，JDBC 连接器可以将它们写入发往数据库的 `WHERE` 条件。让数据源先筛选记录，再把符合条件的行返回给引擎，称为谓词下推。本次计划在扫描端仍保留相同条件。因此，只看见 PrestoDB 的过滤表达式，还不能断定条件未传给数据库。[^12]

表 2-2　同一份订单副本在不同访问路径下的读取量

| 源端条件 | 查询写法 | 返回给引擎 | PostgreSQL 端实测 |
|---|---|---:|---|
| 无索引 | 整表一次 | 150 万行 | 顺序扫描 1 次，读取 150 万行 |
| 无索引 | 四段合并 | 150 万行 | 顺序扫描 4 次，读取 600 万行 |
| 覆盖索引 | 整表一次 | 150 万行 | 顺序扫描 1 次，读取 150 万行 |
| 覆盖索引 | 四段合并 | 150 万行 | 索引扫描 4 次，返回 150 万索引项 |

注　源端取独立探测前后的计数器差值。顺序读行数和索引项数均不等于磁盘读取字节数。[^13]

没有索引时，每段查询都要遍历全表才能选出约四分之一的记录。平均每检查四行才返回一行。增加以订单号为键、同时包含客户号的覆盖索引后，数据库可以按边界定位相应区间。此时，整表查询仍采用顺序扫描，四段查询的顺序扫描次数则降至零。两组计时均未显示分段查询有稳定优势，原始耗时与波动范围见实验附录。

回到第 2.2 节的跨源查询。两个 Worker 各读取 750 万条订单，其中一个还读了 50 万条名单记录。按日期筛出的 8,166,238 条订单中，有 2,722,883 条匹配到名单。名单只由一个节点读取，两个节点却共同完成了连接。连接器决定数据怎样进入集群，记录在节点间怎样重新组织则由分布式执行计划决定。[^14]

[^1]: R. Sethi 等，[Presto: SQL on Everything](https://trino.io/Presto_SQL_on_Everything.pdf#page=3)，ICDE 2019，第 III–IV 节。
[^2]: 本组[名单变更与恢复的计数记录](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/groups.csv)。小样例验证已提交的更新对后续查询可见。
[^3]: PrestoDB 0.298.1，[StaticCatalogStore 第 88–123 行](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/metadata/StaticCatalogStore.java#L88-L123)。
[^4]: 本组[目录配置](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/cluster.py#L28-L30)。PrestoDB 0.298.1，[TpchMetadata 第 166–179 行](https://github.com/prestodb/presto/blob/0.298.1/presto-tpch/src/main/java/com/facebook/presto/tpch/TpchMetadata.java#L166-L179)。
[^5]: PrestoDB 0.298.1，[BaseJdbcClient 第 240–270 行](https://github.com/prestodb/presto/blob/0.298.1/presto-base-jdbc/src/main/java/com/facebook/presto/plugin/jdbc/BaseJdbcClient.java#L240-L270)，[StandardColumnMappings 第 314–364 行](https://github.com/prestodb/presto/blob/0.298.1/presto-base-jdbc/src/main/java/com/facebook/presto/plugin/jdbc/mapping/StandardColumnMappings.java#L314-L364)。
[^6]: 本组[跨源查询计划](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/large/groups_500k_plan.json)中的表和列句柄。另见[客户名单定义](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/sql/lists.sql)。
[^7]: PrestoDB 0.298.1，[TpchSplitManager 第 45–67 行](https://github.com/prestodb/presto/blob/0.298.1/presto-tpch/src/main/java/com/facebook/presto/tpch/TpchSplitManager.java#L45-L67)，[TpchRecordSetProvider 第 38–68 行](https://github.com/prestodb/presto/blob/0.298.1/presto-tpch/src/main/java/com/facebook/presto/tpch/TpchRecordSetProvider.java#L38-L68)。
[^8]: PrestoDB 0.298.1，[PostgreSqlClient 第 78–79 行](https://github.com/prestodb/presto/blob/0.298.1/presto-postgresql/src/main/java/com/facebook/presto/plugin/postgresql/PostgreSqlClient.java#L78-L79)，[BaseJdbcClient 第 289–300 行](https://github.com/prestodb/presto/blob/0.298.1/presto-base-jdbc/src/main/java/com/facebook/presto/plugin/jdbc/BaseJdbcClient.java#L289-L300)。
[^9]: 本组[逐轮扫描记录](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/trials.csv)。读取单元的核对方法见[实验说明第 5 项](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/README.md)。
[^10]: 本组[首轮语句统计](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/w4/run1_tpch.json)和[分阶段查询记录](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/raw/20261225_091912_00137_76zkk.json.gz)，查询 20261225_091912_00137_76zkk。
[^11]: PrestoDB 0.298.1，[PostgreSqlClient 第 96–104 行](https://github.com/prestodb/presto/blob/0.298.1/presto-postgresql/src/main/java/com/facebook/presto/plugin/postgresql/PostgreSqlClient.java#L96-L104)。另见[pgJDBC 游标取数说明](https://jdbc.postgresql.org/documentation/query/#getting-results-based-on-a-cursor)。
[^12]: 本组[四段扫描计划](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/ranges/plan.json)。PrestoDB 0.298.1，[QueryBuilder 第 235–282 行](https://github.com/prestodb/presto/blob/0.298.1/presto-base-jdbc/src/main/java/com/facebook/presto/plugin/jdbc/QueryBuilder.java#L235-L282)。
[^13]: 本组[源端计数对照](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/range_summary.csv)。统计定义见[PostgreSQL 16 手册第 28.2 节](https://www.postgresql.org/docs/16/monitoring-stats.html)。
[^14]: 本组[各阶段输入和输出](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/e9d962249d1b3afb8e471a0545aeee9038e663c2/work/02/report/experiment/evidence/join_stages.csv)，查询 20261225_091829_00102_76zkk。
