# 01 · 课程报告与实验复核

## 课程报告

- **状态**　第 1 章和摘要初稿已完成，待各章齐稿后统稿。
- **正文**　[第 1 章　PrestoDB 概述](report/chapter.md) · [Word](report/PrestoDB-01.docx) · [PDF](report/PrestoDB-01.pdf) · [合稿短版](report/short.md)。
- **配套材料**　[摘要初稿](report/abstract.md) · [图 1.1 执行时序](report/figures/execution.png) · [SVG 源图](report/figures/execution.svg) · [参考文献](report/refs.md)。
- **核对**　正文按引用次序列出六项外部来源。图 1.1 仅表示执行顺序和阶段重叠关系。
- **交接**　待第 3.1 节正文与第 4 章采用版本确认后，01 统一核对章节导读、摘要、图表、引用和署名，撰写全文结论与小组分工。

## 课堂汇报阶段的实验复核与交接

- **状态** 待校对。05 的正式实验已离线复核，03、04 的技术交接待更新。
- **本次变化** 增加可重复执行的三轮对照实验检查，对照默认与固定策略的三份计划，核实 Fragment 3 流水线边界，修复 README 的 Driver 源码链接。
- **交付物** [复核记录与证据索引](result-check.md) · [离线核对脚本](verify-results.py) · [单表计数](evidence/local-check.tsv) · [跨源结果](evidence/local-query.tsv) · [全场交接](integration.md)。
- **已验证** 单表核算为零售 11 单、企业 21 单。六次查询结果一致，两个 Worker 每轮均有完成记录，十二条 Join 输入与相应策略吻合。03 与 05 的默认计划一致。
- **交接** 03 更新两路输入与三条流水线的说明。04 修正源码行号和并发描述。06 按查询 ID 关联固定策略的输入与耗时。01 在相关 PR 合入后按[验收清单](result-check.md#交接与验收)复查。
