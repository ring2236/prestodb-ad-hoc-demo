"""Capture the Compose demo's results, plans and comparable Join measurements."""

import argparse
import csv
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[2]
STRATEGIES = {"BROADCAST": "REPLICATED", "PARTITIONED": "PARTITIONED"}
JOIN_INPUT_OPERATORS = {"LookupJoinOperator": "probe", "HashBuilderOperator": "build"}
METRICS = (
    "elapsedTime",
    "peakUserMemoryReservation",
    "peakNodeTotalMemory",
    "shuffledPositions",
    "shuffledDataSize",
)


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, encoding="utf-8")


class Presto:
    def __init__(self, port):
        self.origin = f"http://127.0.0.1:{port}"
        self.opener = build_opener(ProxyHandler({}))

    def request(self, path, headers, data=None):
        with self.opener.open(Request(self.origin + path, data, headers), timeout=30) as response:
            return json.load(response)

    def run(self, sql, strategy=None):
        headers = {"X-Presto-User": "demo", "X-Presto-Source": "course-agent05"}
        if strategy:
            headers["X-Presto-Session"] = f"join_distribution_type={strategy}"
        rows = []
        deadline = monotonic() + 90
        page = self.request("/v1/statement", headers, sql.encode())
        while True:
            if "error" in page:
                raise RuntimeError(f"{page['id']}: {page['error']['message']}")
            rows.extend(page.get("data", []))
            if not page.get("nextUri"):
                return page["id"], rows
            if monotonic() > deadline:
                raise TimeoutError(f"Query {page['id']} did not finish within 90 seconds")
            next_uri = urlsplit(page["nextUri"])
            path = next_uri.path + (f"?{next_uri.query}" if next_uri.query else "")
            page = self.request(path, headers)

    def stats(self, query_id):
        return self.request(f"/v1/query/{query_id}", {"X-Presto-User": "demo"})


def query_stages(stage):
    yield stage
    for child in stage["subStages"]:
        yield from query_stages(child)


def worker_tasks(stages, worker_addresses):
    counts = dict.fromkeys(worker_addresses, 0)
    for stage in stages:
        for task in stage["latestAttemptExecutionInfo"]["tasks"]:
            status = task["taskStatus"]
            address = urlsplit(status["self"]).netloc
            if address in counts and status["state"] == "FINISHED":
                counts[address] += 1
    return list(counts.values())


def join_inputs(stages, strategy, query_id):
    matches = [
        (stage["plan"], operator)
        for stage in stages
        for operator in stage["latestAttemptExecutionInfo"]["stats"]["operatorSummaries"]
        if operator["operatorType"] in JOIN_INPUT_OPERATORS
    ]
    if (
        sorted(operator["operatorType"] for _, operator in matches) != sorted(JOIN_INPUT_OPERATORS)
        or len({(plan["id"], operator["planNodeId"]) for plan, operator in matches}) != 1
    ):
        raise RuntimeError(f"{query_id}: expected a probe and build operator for the same Join")

    plan, operator = matches[0]
    node_id = operator["planNodeId"]
    node = plan["root"]
    while node["id"] != node_id and "source" in node:
        node = node["source"]
    if node["id"] != node_id or node.get("distributionType") != STRATEGIES[strategy]:
        raise RuntimeError(f"{query_id}: expected {STRATEGIES[strategy]} at Join node {node_id}")

    by_type = {operator["operatorType"]: operator for _, operator in matches}
    return [
        {
            "fragment": plan["id"],
            "joinPlanNodeId": node_id,
            "distribution": node["distributionType"],
            "side": side,
            "operatorType": operator_type,
            "inputPositions": by_type[operator_type]["inputPositions"],
            "inputDataSizeInBytes": by_type[operator_type]["inputDataSizeInBytes"],
        }
        for operator_type, side in JOIN_INPUT_OPERATORS.items()
    ]


def write_tsv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def capture(output, source_commit, host):
    output.mkdir(parents=True)
    nodes = command("bash", "demo/run.sh", "status")
    active_nodes = [
        (node, coordinator) for node, coordinator, state in (
            row.split("\t") for row in nodes.splitlines()
        ) if state.lower() == "active"
    ]
    workers = sorted(node for node, coordinator in active_nodes if coordinator == "false")
    if len(workers) != 2 or sum(role == "true" for _, role in active_nodes) != 1:
        raise RuntimeError(f"Expected 1 active Coordinator and 2 active Workers:\n{nodes}")

    port = command("docker", "compose", "port", "coordinator", "8080").strip().rsplit(":", 1)[1]
    presto = Presto(int(port))
    sql = (ROOT / "demo/orders-by-group.sql").read_text(encoding="utf-8").strip().removesuffix(";")
    _, [[version]] = presto.run("SELECT DISTINCT node_version FROM system.runtime.nodes")
    _, addresses = presto.run("SELECT node_id, http_uri FROM system.runtime.nodes")
    node_addresses = dict(addresses)
    worker_addresses = [urlsplit(node_addresses[node]).netloc for node in workers]
    _, [[order_rows]] = presto.run("SELECT count(*) FROM tpch.tiny.orders")
    environment = {
        "capturedAtUTC": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": host,
        "sourceCommit": source_commit,
        "prestoVersion": version,
        "dockerEngine": command("docker", "version", "--format", "{{.Server.Version}}").strip(),
        "dockerCompose": command("docker", "compose", "version", "--short").strip(),
        "coordinatorLoopbackPort": int(port),
        "services": command(
            "docker", "compose", "ps", "--format", "{{.Service}}\t{{.Image}}\t{{.State}}"
        ).splitlines(),
        "tpcHTinyOrdersRows": order_rows,
    }
    (output / "environment.json").write_text(json.dumps(environment, indent=2) + "\n", encoding="utf-8")
    (output / "status.tsv").write_text(nodes, encoding="utf-8")
    for mode in ("check", "query"):
        (output / f"{mode}.tsv").write_text(command("bash", "demo/run.sh", mode), encoding="utf-8")
    verified = command(
        "python3", "work/01/verify-results.py", str(output / "check.tsv"), str(output / "query.tsv")
    )
    (output / "verify.txt").write_text(verified, encoding="utf-8")
    expected = [
        [group, int(count)] for group, count in (
            row.split("\t") for row in (output / "query.tsv").read_text(encoding="utf-8").splitlines()
        )
    ]
    _, [[plan]] = presto.run("EXPLAIN (TYPE DISTRIBUTED) " + sql)
    (output / "plan.txt").write_text(plan.rstrip() + "\n", encoding="utf-8")
    for strategy in STRATEGIES:
        presto.run(sql, strategy)

    measurements = []
    join_measurements = []
    for round_number, strategies in enumerate(
        (tuple(STRATEGIES), tuple(reversed(STRATEGIES)), tuple(STRATEGIES)), 1
    ):
        for strategy in strategies:
            query_id, rows = presto.run(sql, strategy)
            if rows != expected:
                raise RuntimeError(f"{strategy} round {round_number}: unexpected rows {rows}")
            info = presto.stats(query_id)
            stats = info["queryStats"]
            stages = list(query_stages(info["outputStage"]))
            tasks = worker_tasks(stages, worker_addresses)
            if not all(tasks):
                raise RuntimeError(f"{query_id}: expected work on both Workers, got {tasks}")
            sample = {"round": round_number, "strategy": strategy, "queryId": query_id}
            measurements.append({
                **sample,
                "worker1FinishedTasks": tasks[0],
                "worker2FinishedTasks": tasks[1],
                **{metric: stats[metric] for metric in METRICS},
                **dict(expected),
            })
            join_measurements.extend(
                {**sample, **record} for record in join_inputs(stages, strategy, query_id)
            )
    write_tsv(output / "comparison.tsv", measurements)
    write_tsv(output / "join-inputs.tsv", join_measurements)

    for strategy, distribution in STRATEGIES.items():
        query_id, [[analysis]] = presto.run("EXPLAIN ANALYZE " + sql, strategy)
        found = re.findall(r"Distribution:\s*(REPLICATED|PARTITIONED)\b", analysis)
        if found != [distribution]:
            raise RuntimeError(f"{query_id}: expected {distribution} at the Join, got {found}")
        (output / f"{strategy.lower()}-analyze.txt").write_text(
            analysis.rstrip() + "\n", encoding="utf-8"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=lambda path: Path(path).resolve(), required=True,
                        help="new directory for the captured output")
    parser.add_argument("--source-commit", required=True, help="Git commit used for the demo inputs")
    parser.add_argument("--host", required=True, help="label for the machine running the demo")
    args = parser.parse_args()
    capture(args.output, args.source_commit, args.host)
    print(f"Captured and reconciled evidence under {args.output}")


if __name__ == "__main__":
    main()
