# 02 数据访问实验复核说明

本目录只使用合成数据。主报告用 [第 2 章](../chapter.md) 和 [架构图](../architecture.png)，实测作为[独立附录](../appendix.md)。图 2-1 的对象存储用于说明通用架构。实际测试使用动态生成的 TPC-H 数据和 PostgreSQL 表，没有部署对象存储。实验关注数据访问，不能与 05 的 Docker 扩容耗时直接拼接。

## 不启动集群的复核方式

在本目录使用 Python 3.9+ 运行 `python3 verify.py`。仅使用标准库，重新计算本目录中的六张汇总 CSV。脚本校验名单哈希、逐人分组、更新前后及恢复结果、SF10 独立复算、查询 ID、SQL、执行状态、扫描行数、读取节点和计时中位数。保留了 127 组查询结果和 QueryInfo，其中计时对照共 55 次，预热 33 次，其他记录用于正确性、建表、计划和源端计数探测。节点注册的轮询不计入测量。

| 需要核对的内容 | 文件位置 |
|---|---|
| 名单改变及大表计数 | [groups.csv](evidence/groups.csv)、[逐阶段实测](evidence/join_stages.csv)、`change/`、`large/` |
| 扫描规模、节点与分片数 | [汇总](evidence/summary.csv)、[逐轮与每个节点行数](evidence/trials.csv)、`w1/`、`w2/`、`w4/` |
| 单表与四段扫描 | [汇总](evidence/range_summary.csv)、[逐轮](evidence/range_trials.csv)、`ranges/`、`indexed/` |
| 版本和节点 | [主机](evidence/prepare/host.json)、[数据库](evidence/postgres.json)、`nodes-*.json` |
| 同学可复用的两档名单 | [1 万](evidence/groups_10k.csv.gz)、[50 万](evidence/groups_500k.csv.gz)、[建表脚本](sql/lists.sql) |

所有结果路径均相对 `evidence/`。明细 JSON 包含 SQL、查询 ID、客户端结果、计时及进程 CPU 原始读数。按 ID 在 `raw/<query_id>.json.gz` 中定位 PrestoDB 返回的完整 QueryInfo。解压计划结果 JSON 后，`rows[0][0]` 是计划文本。`plan_*` 与 `analyze_*` 属于单独执行的语句，五次正式计时来自 `run1` 至 `run5`。三轮预热按 `warm1` 至 `warm3` 保存。

## 设计与口径

1. 在独立 PostgreSQL 库中执行 [seed.sql](sql/seed.sql) 和 [lists.sql](sql/lists.sql)。两档名单均以编号为主键，分别包含 6,000 / 4,000 和 300,000 / 200,000 名零售 / 企业客户。按编号确定分组，不代表真实消费画像。小样例只用于变更验证，脚本用单独连接提交 [改组](sql/reassign.sql) 并 [还原](sql/restore.sql)，每次重跑 [原查询](sql/a.sql)。
2. [SF10 跨源 SQL](sql/scale.sql) 与 [无 Join 的对照 SQL](sql/check_scale.sql) 复用相同日期条件，后者只对订单按编号范围和规则计数。对应的两条大表查询各执行一次用于计数，无法用于策略性能排名。实际分区连接可以在 `large/groups_500k_plan.json` 和原始计划里核对。保留这两档名单供 06 控制 Join 策略时使用。
3. 仅为控制单源读取的列值，用 [CTAS](sql/copy.sql) 将 SF1 两个 bigint 列物化到临时 PG 表。订单号唯一值 1,500,000 个，订单号合计 4,499,987,250,000，客户号合计 112,509,060,862。两边都用 [同一聚合](sql/scan.sql) 避免只统计元数据。该复制步骤仅服务于扫描对照，跨源 SQL 直接读取原生两源。
4. PrestoDB 0.298.1-9e1b45f，PostgreSQL 16.16，Corretto 17.0.21.1，单机独立 JVM，关闭 PostgreSQL 并行 Gather。依次使用 1、2、4 个 Worker，协调节点不参与源扫描。两档 TPC-H Catalog 对应每节点 4 和 1 个 Split。4 节点增设后者，三个查询按正反顺序轮换。没有绑核、固定 CPU 配额或多机网络隔离。动态生成、JIT、缓存、后台负载与固定测试顺序都可能影响耗时，不将差值全部归因于某个组件。
5. 递归遍历每个 Stage 最新尝试的任务，以 `taskStatus.self` 的地址与节点清单匹配。只统计含 TableScan 或 ScanFilterAndProject 的输入流水线，将其 `completedDrivers` 和扫描算子的 `totalDrivers` 交叉核对。此处普通扫描每个 Split 创建一个 Driver，用它核对连接器按配置应生成的读取单元数。不同查询中的节点可能变化。正文中的数量指非零输入节点数，不能由此断定所有任务在同一瞬间运行。整条语句的 `totalSplits` 还包含其他流水线，例如四节点 TPC-H 的 33 对应其中 16 个读取单元。
6. 查询时间采用 `queryStats.elapsedTime` 自带精度。Worker 等效核数按客户端计时区间内所有 Worker JVM 的用户态及内核态 CPU 秒数变化之和除以实耗秒数。macOS 通过 proc_pid_rusage 读取并用 mach_timebase_info 转换。它包含 GC、编译等后台工作，不能当作机器总 CPU 利用率。另保留引擎自身的 totalCpuTime。
7. [四段查询](sql/pg_ranges.sql) 在同一张副本上用四个互斥范围覆盖所有非空订单号。四分支由 SQL 明确指定，单个 JDBC 扫描的切分规则保持不变。分别在无索引、[新增覆盖索引](sql/pg_index.sql) 后独立预热和计时。每个条件再执行一对不计时探测，pg1 减 pg0 是单次扫描，pg2 减 pg1 是四段扫描。pg*.json 的列依次为 seq_scan、seq_tup_read、idx_scan，pg*_idx.json 为 idx_scan、idx_tup_read、idx_tup_fetch。独立记录的等价单段 EXPLAIN 只辅助解释源端计划，实际访问计数来自 PostgreSQL。表中索引项与顺序读行、网络字节和磁盘读量是不同指标。

## 本机复现

原始环境为 macOS arm64。安装 Python 3.12 和 pg8000 1.31.2，准备 PostgreSQL 16 的 bin 目录、JDK 17 和 [PrestoDB 发行包](https://repo.maven.apache.org/maven2/com/facebook/presto/presto-server/0.298.1/presto-server-0.298.1.tar.gz)。将 PGBIN、JAVA_HOME、PRESTO_HOME 分别设置为对应绝对路径。保持本机 25432 和 28080 至 28084 端口空闲，在本目录运行 `bash reproduce.sh`。建议使用独立测试环境。脚本在新的临时目录构造单独的库和配置，生成随机密码，依次调用采集脚本并在结束时关闭进程。运行结果位于脚本打印的 results 目录。临时目录内还保留数据库文件和私有配置，只需分享 results。提供的外层脚本整合了分步执行的命令，已做语法检查。不同机器上的执行时间、统计更新延迟和计划可能不同。

[连接器注册](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/connector/ConnectorManager.java#L458-L498)、[TPC-H 切分](https://github.com/prestodb/presto/blob/0.298.1/presto-tpch/src/main/java/com/facebook/presto/tpch/TpchSplitManager.java#L54-L66)、[PG 继承关系](https://github.com/prestodb/presto/blob/0.298.1/presto-postgresql/src/main/java/com/facebook/presto/plugin/postgresql/PostgreSqlClient.java#L78-L79)、[JDBC 扫描](https://github.com/prestodb/presto/blob/0.298.1/presto-base-jdbc/src/main/java/com/facebook/presto/plugin/jdbc/BaseJdbcClient.java#L289-L300)、[扫描 Driver 创建](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/execution/SqlTaskExecution.java#L444-L460)、[PG 计数器定义](https://www.postgresql.org/docs/16/monitoring-stats.html#MONITORING-PG-STAT-ALL-TABLES-VIEW)和[覆盖索引](https://www.postgresql.org/docs/16/indexes-index-only-scans.html)为本实验的解释依据。
