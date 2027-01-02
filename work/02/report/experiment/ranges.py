"""Repeat PG baseline against four explicit ranges. Run after the main capture."""
from measure import query, ready, out, sql, write, connect
import json, sys
from time import sleep
ready(4)
indexed='--index' in sys.argv
folder='indexed' if indexed else 'ranges'
base=sql('scan').format(table='pg.public.orders_sf1')
text=sql('pg_ranges')
expected=[json.loads((out/'prepare/pg_counts.json').read_text())[0][:3]]
pg=connect()
def source_plan(name):
    rows=pg.run("EXPLAIN (FORMAT JSON) SELECT orderkey, custkey FROM orders_sf1 WHERE orderkey >= 1500000 AND orderkey < 3000000")
    write(folder+'/'+name+'.json',rows)
assert not pg.run("SELECT 1 FROM pg_indexes WHERE tablename='orders_sf1'")
if indexed:
    source_plan('source_plan_before_index')
    pg.run(sql('pg_index'))
    source_plan('source_plan_with_index')
    write(folder+'/index_bytes.json',pg.run("SELECT pg_relation_size('orders02_cover')"))

def pgstats(tag):
    sleep(1.5)
    pg.run('SELECT pg_stat_clear_snapshot()')
    stats=pg.run("SELECT seq_scan, seq_tup_read, idx_scan FROM pg_stat_user_tables WHERE relname='orders_sf1'")
    write(folder+'/'+tag+'.json',stats)
    if indexed:
        write(folder+'/'+tag+'_idx.json',pg.run("SELECT idx_scan, idx_tup_read, idx_tup_fetch FROM pg_stat_user_indexes WHERE indexrelname='orders02_cover'"))
    print(tag,stats)
query('EXPLAIN (TYPE DISTRIBUTED) '+text,folder+'/plan')
for i in range(-2,6):
    kinds=[('plain',base),('ranges',text)]
    for kind,stmt in (kinds if i%2 else kinds[::-1]):
        tag=('warm'+str(i+3)) if i<=0 else ('run'+str(i))
        assert query(stmt,folder+'/'+tag+'_'+kind)==expected
pgstats('pg0')
assert query(base,folder+'/probe_plain')==expected
pgstats('pg1')
assert query(text,folder+'/probe_ranges')==expected
pgstats('pg2')
query('EXPLAIN ANALYZE '+text,folder+'/analyze')
pg.close()
