"""Capture the physical plans and per-fragment counters for query B on local PrestoDB."""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, ProxyHandler, build_opener

HERE = Path(__file__).resolve().parent
SQL = (HERE / 'query.sql').read_text().strip().removesuffix(';')
HTTP = build_opener(ProxyHandler({}))


def request(path, data=None, policy=None):
    headers = {'X-Presto-User': 'demo', 'X-Presto-Source': 'course03'}
    if policy:
        headers['X-Presto-Session'] = 'partial_aggregation_strategy=' + policy
    with HTTP.open(Request(origin + path, data, headers), timeout=100) as resp:
        return json.load(resp)


def query(sql, policy=None):
    data = request('/v1/statement', sql.encode(), policy)
    rows = []
    while True:
        if data.get('error'):
            raise RuntimeError(data['error']['message'])
        rows.extend(data.get('data') or [])
        if not data.get('nextUri'):
            return data['id'], rows
        loc = urlsplit(data['nextUri'])
        data = request(loc.path + ('?' + loc.query if loc.query else ''), policy=policy)


def stages(stage):
    execution = stage['latestAttemptExecutionInfo']
    stats = execution['stats']
    fields = ('operatorType', 'planNodeId', 'totalDrivers', 'inputPositions', 'inputDataSizeInBytes',
              'outputPositions', 'outputDataSizeInBytes')
    yield {'fragment': stage['plan']['id'],
           'taskCount': len(execution['tasks']),
           'workers': len({urlsplit(t['taskStatus']['self']).netloc for t in execution['tasks']}),
           'operators': [{k: op[k] for k in fields} for op in stats['operatorSummaries']]}
    for child in stage['subStages']:
        yield from stages(child)


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def capture(out):
    _, nodes = query('SELECT coordinator, node_version, state FROM system.runtime.nodes')
    if sorted(r[0] for r in nodes if r[2] == 'active') != [False, False, True]:
        raise RuntimeError(nodes)
    _, session = query('SHOW SESSION')
    env = dict(timestamp=datetime.now(timezone.utc).isoformat(), nodes=nodes,
               defaults={r[0]:r[1] for r in session if 'partial_aggregation' in r[0]
                         or r[0] in ('task_concurrency', 'hash_partition_count')})
    print(env, flush=True)
    out.mkdir(parents=True, exist_ok=False)
    save(out / 'environment.json', env)
    answers, counters = [], []
    for policy in ('ALWAYS','NEVER'):
        for typ in ('LOGICAL','DISTRIBUTED'):
            _, [[plan]] = query(f'EXPLAIN (TYPE {typ}) ' + SQL, policy)
            (out / f'{policy}-{typ}.txt').write_text(plan.rstrip() + '\n')
        if ('Aggregate(PARTIAL)' in plan) != (policy == 'ALWAYS'):
            raise ValueError('Unexpected aggregation strategy')
        qid, result = query(SQL, policy)
        print(policy, qid, result, flush=True)
        answers.append(sorted(result))
        info = request('/v1/query/' + qid)
        stats = info['queryStats']
        record = dict(queryId=qid, policy=policy, results=result,
                      queryStats={k:stats[k] for k in ('rawInputPositions','shuffledPositions','shuffledDataSize')},
                      stages=list(stages(info['outputStage'])))
        save(out / (policy + '.json'), record)
        by_id = {str(s['fragment']): s for s in record['stages']}
        if 'RemoteSource[2]' not in plan or by_id['2']['workers'] != 2:
            raise ValueError('Inspect the current fragment layout and worker assignments')
        op, = [o for o in by_id['1']['operators'] if o['operatorType']=='ExchangeOperator']
        counters.append([policy, qid, stats['rawInputPositions'], op['inputPositions'],
                         op['inputDataSizeInBytes'], sum(row[1] for row in result)])
        print(counters[-1], flush=True)
    if answers[0] != answers[1]:
        raise ValueError('Different aggregate results')
    with (out / 'exchange.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['strategy','query_id','scanned_rows','exchange_rows','exchange_bytes','matched_orders'])
        w.writerows(counters)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('port', type=int)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    origin = f'http://127.0.0.1:{args.port}'
    capture(args.output)
