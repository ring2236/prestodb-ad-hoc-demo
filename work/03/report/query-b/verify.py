"""Check query B's saved plans, exchange counters and grouped results offline."""
import argparse
import csv
import json
import re
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def verify(folder, policy, summary):
    plan = (folder / f'{policy}-DISTRIBUTED.txt').read_text(encoding='utf-8')
    fragments = dict(re.findall(r'^Fragment (\d+) (.*?)(?=^Fragment |\Z)', plan, re.M | re.S))
    partial = policy == 'ALWAYS'
    check('ScanFilterProject' in fragments['2'] and "DATE'1995-01-01'" in fragments['2']
          and 'Output partitioning: HASH [orderstatus]' in fragments['2']
          and 'RemoteSource[2]' in fragments['1'] and 'RemoteSource[1]' in fragments['0'],
          f'{policy}: unexpected scan, partitioning or remote source')
    aggregate = 'Aggregate(FINAL)[orderstatus]' if partial else 'Aggregate[orderstatus]'
    check(('Aggregate(PARTIAL)' in fragments['2']) == partial and aggregate in fragments['1'],
          f'{policy}: unexpected aggregation plan')

    record = json.loads((folder / f'{policy}.json').read_text(encoding='utf-8'))
    stages = {s['fragment']: s for s in record['stages']}
    check(record['policy'] == policy and stages['2']['workers'] == 2, f'{policy}: policy or workers')
    answers = sorted(record['results'])
    check([row[0] for row in answers] == ['F', 'O', 'P'], f'{policy}: unexpected groups')
    count = sum(row[1] for row in answers)
    stats = record['queryStats']
    scan = stages['2']['operators']
    check(any(op['operatorType'] == 'HashAggregationOperator' for op in scan) == partial,
          f'{policy}: plan and runtime disagree on partial aggregation')

    # Walk the data flow. Compare each operator's output to its successor's input.
    paths = {
        '2': ['ScanFilterAndProject'] + (['HashAggregation'] if partial else []) + ['PartitionedOutput'],
        '1': ['Exchange', 'LocalExchangeSink', 'LocalExchangeSource', 'HashAggregation',
              'FilterAndProject', 'TaskOutput'],
        '0': ['Exchange', 'TaskOutput'],
    }
    previous = None
    received = {}
    for fragment, path in paths.items():
        for name in path:
            op, = [x for x in stages[fragment]['operators'] if x['operatorType'] == name + 'Operator']
            incoming = (op['inputPositions'], op['inputDataSizeInBytes'])
            if previous is not None:
                check(incoming == previous, f'{policy} F{fragment} {name}: {incoming} != {previous}')
            previous = (op['outputPositions'], op['outputDataSizeInBytes'])
            if name == 'ScanFilterAndProject':
                check(incoming[0] == stats['rawInputPositions'] == 15_000_000 and previous[0] == count,
                      f'{policy}: scan and result counts disagree')
            if name == 'Exchange':
                received[fragment] = incoming
    rows, size = received['1']
    check(previous == received['0'] and previous[0] == len(answers), f'{policy}: final results')
    check(rows + received['0'][0] == stats['shuffledPositions'], f'{policy}: shuffledPositions')
    expected = [policy, record['queryId'], stats['rawInputPositions'], rows, size, count]
    check(summary == list(map(str, expected)), f'{policy}: exchange.csv disagrees with JSON')
    print(f'{policy}: F2 -> F1 {rows:,} rows / {size:,} B, F1 -> F0 {previous[0]} rows / {previous[1]} B')
    return answers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', nargs='?', type=Path, default=Path(__file__).with_name('raw'))
    folder = parser.parse_args().folder
    with (folder / 'exchange.csv').open(encoding='utf-8', newline='') as stream:
        reader = csv.reader(stream)
        next(reader)
        summaries = {line[0]: line for line in reader}
    first, second = [verify(folder, key, summaries[key]) for key in ('ALWAYS', 'NEVER')]
    check(first == second, 'Counts or amounts differ between policies')
    print(f'OK: F, O, P counts and amounts agree for {sum(row[1] for row in first):,} orders.')


if __name__ == '__main__':
    main()
