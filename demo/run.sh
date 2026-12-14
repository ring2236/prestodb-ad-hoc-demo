#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
query=$(cat demo/orders-by-group.sql)

run_sql() {
    docker compose exec -T coordinator presto-cli --output-format TSV --execute "$1"
}

case "${1:-query}" in
    status)
        run_sql "SELECT node_id, coordinator, state FROM system.runtime.nodes ORDER BY coordinator DESC, node_id"
        ;;
    check)
        run_sql "SELECT custkey, customer_group FROM pg.public.customer_groups ORDER BY custkey"
        run_sql "SELECT custkey, count(*) FROM tpch.tiny.orders WHERE custkey IN (1, 2, 4) AND orderdate >= DATE '1995-01-01' GROUP BY custkey ORDER BY custkey"
        ;;
    query)
        run_sql "$query"
        ;;
    plan)
        run_sql "EXPLAIN (TYPE DISTRIBUTED) $query"
        ;;
    compare)
        for strategy in BROADCAST PARTITIONED; do
            printf '\n=== %s ===\n' "$strategy"
            run_sql "SET SESSION join_distribution_type = '$strategy';
$query
EXPLAIN ANALYZE $query"
        done
        ;;
    *)
        printf '用法：bash demo/run.sh [status|check|query|plan|compare]\n' >&2
        exit 2
        ;;
esac
