# 02 系统架构与数据访问

- **状态** 课程报告和补充实验已交付，待 01 统稿。
- **本次变化** 第 2 章扩写为四节，正文约 2,400 字。沿同一条跨源 SQL 说明存算分离、Catalog 解析、元数据与类型映射、Split 划分和谓词下推。图 2-1 的对象存储用于原理说明，表 2-1 和表 2-2 取自 TPC-H 和 PostgreSQL 实测。
- **合稿材料** [正文](report/chapter.md)、[Word 正文](report/02-系统架构与数据访问.docx)、[架构图 PNG](report/architecture.png) 和 [SVG 源图](report/architecture.svg)。
- **补充材料** [实验附录](report/appendix.md)、[Word 附录](report/02-跨源读取实验附录.docx)、[复核说明和原始数据](report/experiment/README.md)、[完整下载包](02-报告与实验复核包.zip)。
- **验证** 扩写沿用原始记录，已核对正文 SQL、两张表及分片计数。单机多 JVM 实测覆盖名单改组与还原、两档 SF10 跨源计数、1、2、4 个 Worker 扫描、手动分段及覆盖索引对照。55 次正式计时、127 份查询记录可在仓库根目录运行 `python3 work/02/report/experiment/verify.py` 离线复核。
- **交接** 01 可按篇幅选用四节正文、图 2-1 及两张正文表。附录独立保留，计时结果与 05 的 Docker 实验分开解读。06 可复用 [1 万人名单](report/experiment/evidence/groups_10k.csv.gz) 和 [50 万人名单](report/experiment/evidence/groups_500k.csv.gz)。

## 课堂汇报阶段记录

- **状态** 已交付逐页素材，读表实测与终稿复核待依赖。
- **本次变化** 补齐 05:00–11:00 的三页正文、讲稿和架构示意，核对两个 Catalog 与 Compose、SQL 和初始化数据的对应关系。现有连接器配置符合本次演示约定。
- **交付物** [逐页内容和讲稿](slides.md) · [架构示意图](architecture.svg) · [独立读表核验](read-check.md)。
- **验证或待验证** 已静态核对镜像版本、节点角色、共享 Catalog 挂载、服务名、端口、数据库、表名和样例分组。本机没有 Docker，两个数据入口的实际读表需由 05 在演示环境采集。图和文中的预期值均有来源或配置依据。
- **交给谁／需要谁** 01 合入三页并在终稿形成后交 02 复核术语与口语表述。05 按核验步骤采集两张表的读取结果，若配置有联动问题回传失败命令和日志。03 从两路扫描接到执行计划。
