## 参考文献与项目依据

［1］Sethi R. 等. [Presto: SQL on Everything](https://trino.io/Presto_SQL_on_Everything.pdf#page=3). ICDE, 2019, 第 III–IV 节，尤其是图 4 与 §IV-D、§IV-E。另见 [PrestoDB 0.298.1 执行模型](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/overview/concepts.rst)。

［2］小组[跨源统计 SQL](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/3ebca7ebee3654da4b5fa1e866d3f11232147030/demo/orders-by-group.sql)、[默认执行统计](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/3ebca7ebee3654da4b5fa1e866d3f11232147030/work/03/evidence/plan-analyze-default.txt)及 [LocalExecutionPlanner.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sql/planner/LocalExecutionPlanner.java#L3288-L3371)。两路输入与三条流水线的对应关系见[小组源码笔记](https://github.com/ring2236/prestodb-ad-hoc-demo/blob/3ebca7ebee3654da4b5fa1e866d3f11232147030/work/04/driver-source-notes.md)。

［3］PrestoDB 0.298.1. [Driver.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/Driver.java#L436-L534)、[Page.java](https://github.com/prestodb/presto/blob/0.298.1/presto-common/src/main/java/com/facebook/presto/common/Page.java#L59-L110) 与 [TaskOutputOperator.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/TaskOutputOperator.java#L133-L150)。

［4］PrestoDB 0.298.1. [OrderByOperator.java](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/operator/OrderByOperator.java#L199-L375) 与 [Java Worker 排序溢写开关](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/sessionpropertyproviders/JavaWorkerSessionPropertyProvider.java#L180-L183)。

［5］PrestoDB 0.298.1. [客户端 REST 协议](https://github.com/prestodb/presto/blob/0.298.1/presto-docs/src/main/sphinx/develop/client-protocol.rst)与[扫描计数的来源](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/util/QueryInfoUtils.java#L54-L83)。

［6］王嘉楠负责部分的查询 C 补充材料。[实验方法与 SQL](query-c/README.md)、[执行计划与环境](query-c/raw/)、[逐轮结果](query-c/raw/runs.csv)、[逐次响应记录](query-c/raw/events.csv)。
