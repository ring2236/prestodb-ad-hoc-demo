# 01 · 订单结果核对

## 查询口径

- 订单来自 `tpch.tiny.orders`。日期条件是 `orderdate >= DATE '1995-01-01'`，含当天。
- 分组来自 `pg.public.customer_groups`。预期分组为 1 和 2 属于 `retail`，4 属于 `enterprise`。`customers.sql` 中 `custkey` 是主键，每个客户只匹配一个分组。
- 查询是内连接，统计匹配的订单行数。缺分组的客户排除。有分组的客户若没有合格订单，该客户的单独计数按 0 处理。整个分组若没有合格订单，原查询结果中没有该分组行。

## 从两张表分别核算

1. 用 `bash demo/run.sh status` 确认节点记录和状态，保留版本、代码提交和运行命令。
2. 用 `bash demo/run.sh check` 分别读取客户分组和各客户计数，逐行确认 1、2、4 的分组，再记录客户 1、2、4 的订单数。其中第一份输出来自 PostgreSQL，第二份来自 TPC-H 订单。
3. 从单表结果算出 `retail = n₁ + n₂`、`enterprise = n₄`，按上面的缺行规则组成预期结果。
4. 用 `bash demo/run.sh query` 执行跨源 SQL，逐组比对分组名称和订单数。若有差异，先核对日期是否含当天，接着检查名单、连接键和分组。
5. 收到 05 的正式证据后，沿相同口径再验一次，在正式复核记录中注明 05 的原始输出路径。

## 用脚本复核

在仓库根目录执行以下命令，或把最后一行中的两个路径替换为 05 已发布的原始 TSV。使用 Python 3 标准库。已有输出可离线复核。

```bash
mkdir -p results
bash demo/run.sh check > results/check.tsv &&
    bash demo/run.sh query > results/query.tsv &&
    python3 work/01/verify-results.py results/check.tsv results/query.tsv
```

`check` 先输出客户分组，再输出各客户的订单数。`query` 输出跨源查询的分组统计。两份文件都使用命令的原始标准输出，不添加列名或分隔行。脚本读入仓库的分组初始化 SQL 校验名单，按组累加单表计数，再逐组和跨源输出比对。遇到分组不符、重复计数或统计差异时会报错并返回非零退出码。

本地预跑的两份原始行采用同口径 TSV，可直接验证：

```bash
python3 work/01/verify-results.py work/01/evidence/local-check.tsv work/01/evidence/local-query.tsv
```

## 01 本地预跑

以小组仓库提交 `778b983` 为输入，使用 PrestoDB 0.298.1 发布包，节点报告版本为 `0.298.1-9e1b45f`。1 个 Coordinator、2 个 Worker 都是 active，PostgreSQL 16 在同机容器中运行。Presto 进程直接运行于同一台 Linux 主机，按仓库配置启用 TPC-H 和 PostgreSQL 两个 Catalog，调整了端口和 JVM 堆上限。SQL 经 Coordinator 的 HTTP 接口分别执行，按客户计数从两份单表输出汇总。

| 客户编号 | 分组表实测 | 日期条件后的单表订单数 |
| --- | --- | ---: |
| 1 | `retail` | 6 |
| 2 | `retail` | 5 |
| 4 | `enterprise` | 21 |

| 分组 | 单表核算 | 跨源 SQL 实测 |
| --- | --- | ---: |
| `enterprise` | 21 | 21 |
| `retail` | 6 + 5 = 11 | 11 |

原始计数与结果见 [单表读取 TSV](evidence/local-check.tsv) 和 [跨源查询 TSV](evidence/local-query.tsv)。两份 TSV 来自本地预跑的 Coordinator HTTP 接口，行格式与仓库命令一致。终稿数字需对照 05 在正式演示环境发布的输出。

## 05 → 01 交接

05 在 `work/05/evidence/` 提供正式演示环境的版本和配置、节点状态、两份原始 TSV 和执行计划，保留采集命令。01 用上面的复核脚本逐组对照，再把核对后的数字和证据路径交给 06 核查并用于终稿。

[订单 SQL](../../demo/orders-by-group.sql) · [分组初始化](../../demo/customers.sql) · [仓库的同口径核查命令](../../demo/run.sh) · [PrestoDB 0.298.1 发布包](https://github.com/prestodb/presto/releases/tag/0.298.1)
