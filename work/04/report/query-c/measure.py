"""Run the two read-only SF10 queries against a local PrestoDB coordinator."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

SQL = "SELECT orderkey FROM tpch.sf10.orders WHERE orderdate >= DATE '1998-05-01'"
QUERIES = {"direct": SQL, "sorted": SQL + " ORDER BY orderkey"}
HEADERS = {"X-Presto-User": "demo", "X-Presto-Source": "course04"}
opener = build_opener(ProxyHandler({}))


def query(origin, sql):
    path, body = '/v1/statement', sql.encode()
    rows, events = [], []
    start = time.monotonic_ns()
    while True:
        with opener.open(Request(origin + path, body, HEADERS), timeout=60) as resp:
            raw = resp.read()
        elapsed = round((time.monotonic_ns() - start) / 1e6, 3)
        page = json.loads(raw)
        if page.get("error"):
            raise RuntimeError(page['error']['message'])
        batch = page.get("data") or []
        rows.extend(batch)
        events.append(dict(elapsed_ms=elapsed, state=page["stats"]["state"],
                           processedRows=page["stats"]["processedRows"],
                           batch_rows=len(batch), has_next=bool(page.get("nextUri"))))
        if not page.get("nextUri"):
            return page["id"], rows, events
        next_uri = urlsplit(page["nextUri"])
        path = next_uri.path + ("?" + next_uri.query if next_uri.query else "")
        body = None


def main(port, out, start, stop):
    origin = f'http://127.0.0.1:{port}'
    _, nodes, _ = query(origin, "SELECT coordinator, node_version, state FROM system.runtime.nodes")
    if sorted(row[0] for row in nodes) != [False, False, True] or any(r[2] != 'active' for r in nodes):
        raise RuntimeError(f"Expected two active workers and one coordinator: {nodes}")
    _, settings, _ = query(origin, 'SHOW SESSION')
    env = dict(nodes=nodes, sql=QUERIES, start_utc=datetime.now(timezone.utc).isoformat(),
               session={r[0]:r[1] for r in settings if r[0] in
                        ('spill_enabled', 'order_by_spill_enabled', 'distributed_sort', 'task_concurrency')})
    print(env, flush=True)
    if start:
        old = json.loads((out / "environment.json").read_text())
        if any(old[k] != env[k] for k in ('sql', 'session')) or sorted(old['nodes']) != sorted(nodes):
            raise ValueError('Environment changed')
        with (out / 'runs.csv').open() as f:
            completed = [(int(r['round']), r['query']) for r in csv.DictReader(f)]
        if sorted(completed) != [(i,k) for i in range(start) for k in sorted(QUERIES)]:
            raise ValueError('Only resume after a complete pair')
    else:
        out.mkdir(parents=True, exist_ok=False)
        (out / "environment.json").write_text(json.dumps(env, indent=2) + '\n')
        for key, sql in QUERIES.items():
            _, plan, _ = query(origin, "EXPLAIN (TYPE DISTRIBUTED) " + sql)
            (out / (key + ".txt")).write_text(plan[0][0].rstrip() + '\n')
    expected = None
    with (out / 'events.csv').open('a', newline='') as ev, (out / 'runs.csv').open('a', newline='') as runs:
        ew = csv.writer(ev, lineterminator='\n')
        rw = csv.writer(runs, lineterminator='\n')
        fields = ['round','query','query_id']
        if not start:
            ew.writerow(fields + ['elapsed_ms','state','processedRows','batch_rows','has_next'])
            rw.writerow(fields + ['first_ms','end_ms','rows_at_first','rows_at_end','result_rows'])
        for i in range(start, stop + 1):  # Round zero is warm-up.
            for key in (['sorted', 'direct'] if i > 0 and i % 2 == 0 else ['direct', 'sorted']):
                qid, rows, events = query(origin, QUERIES[key])
                ids = [row[0] for row in rows]
                if expected is None:
                    expected = sorted(ids)
                if not expected or (ids if key == 'sorted' else sorted(ids)) != expected:
                    raise RuntimeError(f'Order key mismatch: {qid}')
                first = next(e for e in events if e['batch_rows'])
                last = events[-1]
                if last['processedRows'] != 15_000_000 or last['state'] != 'FINISHED':
                    raise RuntimeError(str(last))
                ew.writerows([[i,key,qid,*e.values()] for e in events])
                line = [i,key,qid,first['elapsed_ms'],last['elapsed_ms'],first['processedRows'],
                        last['processedRows'],len(ids)]
                rw.writerow(line)
                ev.flush()
                runs.flush()
                print(*line, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('port', type=int)
    parser.add_argument('output', type=Path)
    parser.add_argument('--start', type=int, default=0)
    parser.add_argument('--stop', type=int, default=5)
    args = parser.parse_args()
    main(args.port, args.output, args.start, args.stop)
