# 05 · 8 分钟演示操作单

## 上台前

从教室要用的电脑打开 `ssh wg`，进入已经准备好的 05 实验目录。首次在另一份仓库副本复跑时，在仓库根目录执行同样的命令。`wg` 的 8080 由别的服务使用，05 的 Compose 覆盖文件让 Docker 只在回环地址分配端口。

```bash
export COMPOSE_PROJECT_NAME=prestodb-agent05
export COMPOSE_FILE=compose.yaml:work/05/compose.wg.yaml
docker compose up -d
mkdir -p results
bash demo/run.sh status
bash demo/run.sh check
bash demo/run.sh query
bash demo/run.sh compare > results/rehearsal-compare.tsv
```

确认 1 个 Coordinator 和 2 个 Worker 均为 `active`。预跑看到零售 11、企业 21 后，把 [读表图](evidence/01-read.png)、[结果图](evidence/02-result.png)、[运行计划图](evidence/03-analyze.png) 预先在电脑本地打开，顺序与讲稿相同。[实测记录](evidence/README.md)

## 台上计时

| 全场时间（本段用时） | 操作与停顿 | 投屏备用 |
| --- | --- | --- |
| 26:00–26:30（0:00–0:30） | 接 04，回到开场问题，切到终端。 | 读表图 |
| 26:30–27:00（0:30–1:00） | 运行 `status`，指第一行 Coordinator 和两行 Worker。 | 同上 |
| 27:00–28:00（1:00–2:00） | 运行 `check`，先指 PostgreSQL 的分组，再指 TPC-H 的三笔计数。停几秒让观众看到两组输出。 | 同上 |
| 28:00–29:10（2:00–3:10） | 切回 SQL，指向 JOIN 条件和日期。口算 `6 + 5 = 11`、`21`。 | 结果图 |
| 29:10–31:00（3:10–5:00） | 运行 `query`，把两行结果分别和刚才的口算对齐，说明统计的是匹配的订单行。 | 同上 |
| 31:00–31:50（5:00–5:50） | 运行并筛选 `compare`。先读两次结果，再指出计划中的分布标签。 | 运行计划图 |
| 31:50–33:30（5:50–7:30） | 切到运行计划图，指 `InnerJoin` 的 32 行和对应 `RemoteSource`。讲清一处差别即可。 | 同上 |
| 33:30–34:00（7:30–8:00） | 用同一个答案、两种分发方式，把取舍交给 06。 | 同上 |

课堂最后一条命令保留完整计划，把要讲的几行单独筛出来。

```bash
bash demo/run.sh compare > results/live-compare.tsv &&
  grep -Eo '^=== (BROADCAST|PARTITIONED) ===|^(enterprise|retail)[[:space:]]+[0-9]+|Distribution: (REPLICATED|PARTITIONED)' results/live-compare.tsv
```

SSH 断开、命令报错，或约 15 秒仍看不到输出时，切到对应图，直接说「我们接着看课前在同一套双 Worker 环境里跑出的结果」。从当前步骤继续，保留 33:30 向 06 的交接。演示结束后在本项目的终端执行 `docker compose down`。[逐页讲稿](slides.md)
