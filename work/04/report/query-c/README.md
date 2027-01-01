# 查询 C　首批返回与扫描进度

这是第 4 章长稿的补充记录。主分支短稿只使用原理图。查询 C 单独运行，和第 3 章跨源订单小样例、第 5 章的 MPP 扩容实验各自独立。

## 环境与 SQL

- 仓库版本 `3ebca7e`。单机 Docker，PrestoDB 0.298.1-9e1b45f，一个 Coordinator、两个 Worker，Coordinator 不参与扫描。三个容器分别限制为 2 个 CPU、4 GiB 内存，JVM 堆上限分别为 2 GiB。只启动 Presto 服务。
- [会话配置与节点](raw/environment.json)显示分布式排序开启，全局溢写关闭。用 TPC-H 连接器按需生成 SF10 数据。计时包含数据生成、执行、网络传输和客户端连续取数的开销。
- [直接返回计划](raw/direct.txt)显示扫描过滤后汇集输出。[排序计划](raw/sorted.txt)增加轮询分发、PartialSort、LocalMerge 与 RemoteMerge。两种查询均未使用 LIMIT。

```sql
SELECT orderkey
FROM tpch.sf10.orders
WHERE orderdate >= DATE '1998-05-01';

SELECT orderkey
FROM tpch.sf10.orders
WHERE orderdate >= DATE '1998-05-01'
ORDER BY orderkey;
```

## 测量方法

1. [采集程序](measure.py)从发送 SQL 前开始用单调时钟计时，连续读取响应。每次读完响应体就记下时间，再解析 JSON。第一次有非空 data 的响应对应首批，最后一个成功且无 nextUri 的响应对应接收完成。服务端 FINISHED 时客户端仍可能有结果未收齐。
2. 第 0 轮为预热，正式测量 5 轮。奇数轮先直接返回，偶数轮先排序。每轮对直接结果在计时区间外排序，再逐项核对编号和重复次数，并检查排序结果顺序。每条 SQL 共扫描 15,000,000 行，返回 585,696 个编号。采集进程在第 1 轮后中断，分批续采时复核了节点和会话配置，只记录成对完成的五轮。
3. [逐次响应记录](raw/events.csv)里的 processedRows 是 [QueryInfoUtils 中的 rawInputPositions](https://github.com/prestodb/presto/blob/0.298.1/presto-main-base/src/main/java/com/facebook/presto/util/QueryInfoUtils.java#L54-L83)。数值来自协调节点汇总，更新可能滞后。batch_rows 是该次 HTTP 响应含有的结果行数。图 4-2 按最先完成的正式轮次绘制，横向只表示事件顺序。
4. [逐轮记录](raw/runs.csv)保留查询 ID、时间（毫秒）、首批与结束时的扫描计数和结果行数。中位数分别按列计算。两个版本都采用流水线，不能把两者的时间差归因于流水线本身。

## 五轮正式结果

| 返回方式 | 首批中位数（秒） | 首批范围（秒） | 收齐中位数（秒） | 收齐范围（秒） |
| --- | ---: | ---: | ---: | ---: |
| 直接返回 | 14.57 | 14.53–14.85 | 18.86 | 18.56–19.65 |
| 排序返回 | 19.38 | 18.88–19.76 | 19.67 | 19.20–20.11 |

两种查询均在单机容器上运行，数值仅适用于这次测量。五轮直接查询首批响应中的扫描计数均为 0，后续更新到 1,500 万。五轮排序查询首批响应中的计数已达到 1,500 万。计数上报的先后不能单独确定物理扫描结束的时刻。

## 复现

在仓库根目录运行。等两个 Worker 加入并显示 active 后执行采集程序。输出目录须为新目录，避免覆盖旧记录。

```bash
cluster=(docker compose -p presto04verify -f compose.yaml -f work/05/compose.wg.yaml -f work/04/report/query-c/limits.yaml)
"${cluster[@]}" up -d --no-deps coordinator worker
"${cluster[@]}" exec -T coordinator presto-cli --execute 'SELECT node_version, coordinator, state FROM system.runtime.nodes'
port=$("${cluster[@]}" port coordinator 8080)
python3 work/04/report/query-c/measure.py "${port##*:}" results/query-c-replay
"${cluster[@]}" down
```
