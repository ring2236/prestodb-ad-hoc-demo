## 参考文献与项目依据

［1］Sethi R. 等. [Presto: SQL on Everything](https://trino.io/Presto_SQL_on_Everything.pdf#page=3). ICDE, 2019，第 III–IV 节。参见 [PrestoDB 执行模型](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/overview/concepts.rst)。

［2］PrestoDB 0.298.1. [SqlParser.java](https://github.com/prestodb/presto/blob/0.298.1/presto-parser/src/main/java/com/facebook/presto/sql/parser/SqlParser.java#L129-L183) 与 [StatementAnalyzer.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/analyzer/StatementAnalyzer.java#L3080-L3137)。核对语法树构造、输入作用域与聚合检查。

［3］PrestoDB 0.298.1. [谓词下推与列裁剪](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/PlanOptimizers.java#L711-L761)、[优化规则次序](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/PlanOptimizers.java#L1069-L1128)、[局部聚合的适用条件与改写](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/iterative/rule/PushPartialAggregationThroughExchange.java#L114-L337)。

［4］PrestoDB 0.298.1. [AddExchanges.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/optimizations/AddExchanges.java#L325-L370) 和 [BasePlanFragmenter.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/BasePlanFragmenter.java#L359-L436)。核对分组键需要的分布、本地交换和远程片段边界。

［5］PrestoDB 0.298.1. [EXPLAIN 文档](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/sql/explain.rst)。查询 B 采用小组 [05 的 SQL 模板](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/802a4546c3e44776ea77d8847a803a926b49ba7a/work/05/evidence/mpp/query.sql)，与 05 读取 Parquet 文件的扩容计时分开。

［6］本组查询 B 的[复现说明](query-b/README.md)、[SQL](query-b/query.sql)、[局部聚合开启计划](query-b/raw/ALWAYS-DISTRIBUTED.txt)、[关闭计划](query-b/raw/NEVER-DISTRIBUTED.txt)、[交换统计](query-b/raw/exchange.csv)、[开启时的运行记录](query-b/raw/ALWAYS.json)、[关闭时的运行记录](query-b/raw/NEVER.json)。图 3-1 是手工示例，表 3-1 来自本次实测。
