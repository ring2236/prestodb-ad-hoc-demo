# 01 · 已完成的工作

- **状态** 已完成本地样例核对、证据归档和全场交接梳理。
- **本次变化** 对照客户分组名单独立汇总单表订单数，再与跨源查询逐组比对。归档两份本地预跑 TSV，提供可离线运行的核对脚本，整理各段的交接问题和合稿验收项。
- **交付物** [结果与复跑命令](result-check.md) · [核对脚本](verify-results.py) · [单表读取 TSV](evidence/local-check.tsv) · [跨源查询 TSV](evidence/local-query.tsv) · [全场交接](integration.md)。
- **已验证** PrestoDB 0.298.1 本地预跑使用 1 个 Coordinator 和 2 个 Worker。单表核算与跨源结果一致，零售 11 单、企业 21 单。脚本已用这两份 TSV 验证。
- **交接** 05 和 06 可按结果核对文档中的格式复用核对脚本。
