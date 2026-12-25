"""Fresh disposable database only. Generates synthetic lists and their fingerprints."""
import json, hashlib, gzip, csv, io
from pathlib import Path
from pg8000.native import Connection
import os
root = Path(__file__).resolve().parent
out = Path(os.environ['RESULTS'])
def connect(db='presto02'):
    return Connection(user='demo', password=Path(os.environ['PGSECRET']).read_text().strip(),
                      host='127.0.0.1', port=25432, database=db, ssl_context=False)
def sql(name):
    return (root/'sql'/f'{name}.sql').read_text().strip().rstrip(';')
if __name__ == '__main__':
    out.mkdir(exist_ok=True, parents=True)
    admin=connect('postgres')
    admin.run('CREATE DATABASE presto02')
    admin.close()
    pg=connect()
    info={'version':pg.run('show server_version'), 'max_parallel_workers_per_gather':pg.run('show max_parallel_workers_per_gather')}
    for name in ['seed','lists']:
        pg.run(sql(name))
    for name,n in [('customer_groups',3),('groups_10k',10000),('groups_500k',500000)]:
        groups=pg.run(f'SELECT customer_group, count(*), min(custkey), max(custkey), sum(custkey)::bigint FROM {name} GROUP BY 1 ORDER BY 1')
        assert sum(row[1] for row in groups)==n
        b=io.BytesIO()
        pg.run(f'COPY (SELECT * FROM {name} ORDER BY custkey) TO STDOUT WITH CSV HEADER',stream=b)
        data=b.getvalue()
        info[name]={'by_group_count_min_max_sum':groups,'sha256_csv':hashlib.sha256(data).hexdigest()}
        (out/f'{name}.csv.gz').write_bytes(gzip.compress(data,mtime=0))
    print(info)
    (out/'postgres.json').write_text(json.dumps(info,indent=2)+'\n')
    pg.close()
