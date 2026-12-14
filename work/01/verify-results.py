"""Reconcile the demo's per-customer counts with its cross-source query."""

import argparse
import csv
import re
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import median


CUSTOMER_SEED = Path(__file__).resolve().parents[2] / "demo/customers.sql"


def read_tsv(path):
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        columns = line.split("\t")
        if len(columns) != 2 or not all(columns):
            raise ValueError(f"{path}:{line_number} 应包含两个非空 TSV 字段")
        rows.append(tuple(columns))
    return rows


def read_counts(rows, path):
    counts = {}
    for key, value in rows:
        try:
            count = int(value)
        except ValueError:
            raise ValueError(f"{path} 中 {key!r} 的订单数不是整数: {value!r}") from None
        if key in counts or count <= 0:
            raise ValueError(f"{path} 中 {key!r} 重复出现或其订单数不是正数")
        counts[key] = count
    return counts


def verify(check_path, query_path):
    with closing(sqlite3.connect(":memory:")) as database:
        database.executescript(CUSTOMER_SEED.read_text(encoding="utf-8"))
        seed = {
            str(customer): group
            for customer, group in database.execute(
                "SELECT custkey, customer_group FROM customer_groups"
            )
        }

    check_rows = read_tsv(check_path)
    assignments = dict(check_rows[:len(seed)])
    if assignments != seed:
        raise ValueError(f"分组表和初始化数据不一致。预期 {seed}，实测 {assignments}")

    customer_counts = read_counts(check_rows[len(seed):], check_path)
    totals = Counter()
    for customer, count in customer_counts.items():
        if customer not in assignments:
            raise ValueError(f"{check_path} 出现名单以外的客户编号 {customer!r}")
        totals[assignments[customer]] += count

    expected = dict(sorted(totals.items()))
    actual = dict(sorted(read_counts(read_tsv(query_path), query_path).items()))
    if actual != expected:
        raise ValueError(f"跨源查询与单表核算不一致。预期 {expected}，实测 {actual}")
    return expected


def records(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", strict=True)
        fields = reader.fieldnames
        if not fields or not all(fields) or len(set(fields)) != len(fields):
            raise ValueError(f"{path} 表头缺失或重复")
        for row in reader:
            if None in row or not all(row.values()):
                raise ValueError(f"{path}:{reader.line_num} 包含缺失或多余的字段")
            yield row


def verify_comparison(directory, totals):
    """Check the three paired rounds archived by 05 for this demo."""
    distributions = {"BROADCAST": "REPLICATED", "PARTITIONED": "PARTITIONED"}
    pending = {(str(i), strategy) for strategy in distributions for i in range(1, 4)}
    times = {strategy: [] for strategy in distributions}
    queries = {}
    for row in records(directory / "comparison.tsv"):
        query = row["queryId"]
        strategy = row["strategy"]
        pair = (row["round"], strategy)
        if pair not in pending or query in queries:
            raise ValueError(f"{query} 的轮次、策略或查询 ID 重复或无效")
        pending.remove(pair)
        queries[query] = pair
        if {g: int(row[g]) for g in ("retail", "enterprise")} != totals:
            raise ValueError(f"{query} 分组结果与单表核算不一致")
        if min(int(row[f"worker{i}FinishedTasks"]) for i in (1, 2)) <= 0:
            raise ValueError(f"{query} 缺少双 Worker 完成记录")
        duration = re.fullmatch(r"(\d+(?:\.\d+)?)(ms|s)", row["elapsedTime"])
        if not duration:
            raise ValueError(f"{query} 耗时格式应为 ms 或 s")
        times[strategy].append(float(duration[1]) * (1000 if duration[2] == "s" else 1))
    if pending:
        raise ValueError(f"缺少查询轮次 {sorted(pending)}")

    # For these fixed strategies, orders are the probe and groups are the build.
    remaining = {(q, side) for q in queries for side in ("probe", "build")}
    for row in records(directory / "join-inputs.tsv"):
        query, side, strategy = row["queryId"], row["side"], row["strategy"]
        if (query, side) not in remaining or queries[query] != (row["round"], strategy):
            raise ValueError(f"{query} 的 Join 输入重复或与查询轮次、策略不符")
        remaining.remove((query, side))
        if (row["fragment"], row["joinPlanNodeId"], row["distribution"]) != (
            "3", "4", distributions[strategy]
        ):
            raise ValueError(f"{query} 与归档的 Join 节点或分布方式不符")
        expected = ("LookupJoinOperator", 8134)
        if side == "build":
            expected = ("HashBuilderOperator", 6 if strategy == "BROADCAST" else 3)
        if (row["operatorType"], int(row["inputPositions"])) != expected:
            raise ValueError(f"{query} 的 {side} 算子或输入行数与归档计划不符")
    if remaining:
        raise ValueError(f"缺少 Join 输入 {sorted(remaining)}")
    return {strategy: median(values) for strategy, values in times.items()}


def main():
    parser = argparse.ArgumentParser(description="用两路单表输出核对 PrestoDB 跨源查询结果")
    parser.add_argument("check_tsv", type=Path, help="demo/run.sh check 的标准输出")
    parser.add_argument("query_tsv", type=Path, help="demo/run.sh query 的标准输出")
    parser.add_argument(
        "--compare", action="store_true",
        help="同时核对 query_tsv 同目录的 05 三轮对照实验归档",
    )
    args = parser.parse_args()

    try:
        totals = verify(args.check_tsv, args.query_tsv)
        if args.compare:
            medians = verify_comparison(args.query_tsv.parent, totals)
    except KeyError as error:
        parser.exit(1, f"核对失败，缺少字段 {error}\n")
    except (OSError, ValueError, sqlite3.Error, csv.Error) as error:
        parser.exit(1, f"核对失败：{error}\n")

    print("核对通过。单表核算与跨源结果一致。")
    for group, count in totals.items():
        print(f"{group}\t{count}")
    if args.compare:
        print("6 次查询与 12 条 Join 输入核对通过。")
        for strategy, elapsed in medians.items():
            print(f"{strategy} 三轮耗时中位数 {elapsed:.2f} ms")


if __name__ == "__main__":
    main()
