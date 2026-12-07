"""Reconcile the demo's per-customer counts with its cross-source query."""

import argparse
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path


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


def main():
    parser = argparse.ArgumentParser(description="用两路单表输出核对 PrestoDB 跨源查询结果")
    parser.add_argument("check_tsv", type=Path, help="demo/run.sh check 的标准输出")
    parser.add_argument("query_tsv", type=Path, help="demo/run.sh query 的标准输出")
    args = parser.parse_args()

    try:
        totals = verify(args.check_tsv, args.query_tsv)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"核对失败：{error}\n")

    print("核对通过。单表核算与跨源结果一致。")
    for group, count in totals.items():
        print(f"{group}\t{count}")


if __name__ == "__main__":
    main()
