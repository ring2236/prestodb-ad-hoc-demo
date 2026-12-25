"""Offline check and metric derivation, Python 3.9+. Must run with assertions enabled."""
import csv, gzip, hashlib, io, json, re, sys
from collections import Counter
from statistics import median
from pathlib import Path
from urllib.parse import urlsplit
if not __debug__: raise SystemExit('Use Python without -O.')
base=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parent/'evidence')
def read(rel):
    return json.loads((base/rel).read_text())
def query(rel):
    data=read(rel+'.json')
    raw=base/'raw'/(data['id']+'.json.gz')
    with gzip.open(raw) as f: q=json.load(f)
    assert q['state']=='FINISHED' and q['queryId']==data['id'] and q['query']==data['sql']
    return data,q
def dump(name,rows):
    with (base/name).open('w',newline='') as stream:
        w=csv.DictWriter(stream,list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
def stages(s):
    yield s
    for part in s['subStages']: yield from stages(part)
def ms(s):
    val,u=re.fullmatch(r'([0-9.]+)(ns|us|ms|s|m)',s).groups()
    return round(float(val)*{'ns':.000001,'us':.001,'ms':1,'s':1000,'m':60000}[u],3)
def scan_details(q,workers):
    scan={}
    for s in stages(q['outputStage']):
        for task in s['latestAttemptExecutionInfo']['tasks']:
            assert task['taskStatus']['state']=='FINISHED'
            for p in task['stats']['pipelines']:
                ops=[o for o in p['operatorSummaries'] if o['operatorType'] in ('TableScanOperator','ScanFilterAndProjectOperator')]
                if not ops:continue
                assert len(ops)==1 and p['inputPipeline']
                assert p['completedDrivers']==ops[0]['totalDrivers']==p['totalDrivers']
                addr=urlsplit(task['taskStatus']['self']).netloc
                node=workers[addr]
                assert node not in scan
                assert p['rawInputPositions']==ops[0]['rawInputPositions']
                scan[node]=(p['rawInputPositions'],p['completedDrivers'])
    return scan
p=read('postgres.json')
for name,size in [('customer_groups',3),('groups_10k',10000),('groups_500k',500000)]:
    data=gzip.decompress((base/(name+'.csv.gz')).read_bytes())
    assert hashlib.sha256(data).hexdigest()==p[name]['sha256_csv']
    n=0
    for i,row in enumerate(csv.DictReader(io.StringIO(data.decode())),1):
        if size>3: assert int(row['custkey'])==i and row['customer_group']==('retail' if i%5<3 else 'enterprise')
        else: assert int(row['custkey'])==[1,2,4][i-1] and row['customer_group']==['retail','retail','enterprise'][i-1]
        n+=1
    assert n==size
changes=[]
keys=dict(query('change/by_customer')[0]['rows'])
assert keys=={1:6,2:5,4:21}
for stage in ['before','changed','restored']:
    r,q=query('change/'+stage); orig=dict(query('change/list_'+stage)[0]['rows'])
    assert orig=={1:('enterprise' if stage=='changed' else 'retail'),2:'retail',4:'enterprise'}
    ref=Counter()
    for key,v in keys.items(): ref[orig[key]]+=v
    assert dict(r['rows'])==dict(ref)
    changes.append(dict(test=stage,query_id=r['id'],retail=ref['retail'],enterprise=ref['enterprise'],total=sum(ref.values())))
for count in [10000,500000]:
    name='groups_'+str(count//1000)+'k'
    r,q=query('large/'+name)
    v,_=query('large/'+name+'_check')
    assert r['rows']==v['rows'] and 'join' not in v['sql'].lower().split('select')[-1]
    assert q['queryStats']['rawInputPositions']==15000000+count
    ref=dict(r['rows'])
    changes.append(dict(test=name,query_id=r['id'],retail=ref['retail'],enterprise=ref['enterprise'],total=sum(ref.values())))
dump('groups.csv',changes)
expected=read('prepare/pg_counts.json')[0]
assert expected[0]==expected[3]==1500000
assert query('prepare/copy')[0]['rows']==[[1500000]]
records=[];result=[]
for n in [1,2,4]:
    nodes=read(f'nodes-{n}.json')
    assert len(nodes)==n+1 and all(node[2].split('-')[0]=='0.298.1' and node[4]=='active' for node in nodes)
    workers={urlsplit(x[1]).netloc:x[0] for x in nodes if not x[3]}
    assert len(workers)==n
    for case in (['tpch','pg'] if n<4 else ['tpch','pg','tpch1']):
        runs=[]
        for i in range(-2,6):
            tag=('run'+str(i)) if i>0 else ('warm'+str(i+3))
            r,q=query(f'w{n}/{tag}_{case}')
            assert r['rows']==[expected[:3]]
            assert q['queryStats']['rawInputPositions']==1500000
            scan=scan_details(q,workers)
            assert sum(x[0] for x in scan.values())==1500000
            count=sum(x[1] for x in scan.values())
            assert count=={'tpch':n*4,'tpch1':n,'pg':1}[case]
            active=sum(x[0]>0 for x in scan.values())
            assert active==(1 if case=='pg' else n)
            duration=ms(q['queryStats']['elapsedTime'])
            cpu=sum(r['workerCpuNsAfter'][j]-v for j,v in r['workerCpuNsBefore'].items())
            cores=round(cpu/1e9/r['clientSeconds'],3) if cpu else None
            z=dict(workers=n,source=case,trial=tag,query_id=r['id'],scan_drivers=count,
                   reading_workers=active,elapsed_ms=duration,engine_cpu_ms=ms(q['queryStats']['totalCpuTime']),
                   worker_cpu_cores=cores,total_rows=r['rows'][0][0],statement_total_splits=r['finalStatementStats']['totalSplits'])
            for k in range(1,5):
                z['worker'+str(k)+'_rows']=scan.get('worker'+str(k),(0,0))[0] if k<=n else ''
            records.append(z)
            if i>0:runs.append(z)
        times=[x['elapsed_ms'] for x in runs]
        result.append(dict(workers=n,source=case,scan_drivers=count,reading_workers=active,
            median_ms=median(times),min_ms=min(times),max_ms=max(times),
            median_worker_cores=median(x['worker_cpu_cores'] for x in runs) if cores else '',
            median_engine_cpu_ms=median(x['engine_cpu_ms'] for x in runs)))
        assert len(runs)==5
assert len(set(r['query_id'] for r in records))==len(records)==56
dump('trials.csv',records);dump('summary.csv',result)
print('PASS: lists, group transitions, SF10 Join checks, 21 warm-ups, 35 timed scans.')
print((base/'groups.csv').read_text(),(base/'summary.csv').read_text(),sep='')
# Show source scan and downstream Join independently rather than relying on the
# whole-query totalSplits (which also counts pipelines unrelated to scans).
joinrows=[]
for size in [10000,500000]:
    name='groups_'+str(size//1000)+'k'
    r,q=query('large/'+name)
    for s in stages(q['outputStage']):
        a=s['latestAttemptExecutionInfo']
        for op in a['stats']['operatorSummaries']:
            if 'Scan' in op['operatorType'] or op['operatorType']=='LookupJoinOperator':
                joinrows.append(dict(source=name,query_id=r['id'],stage=s['stageId'].split('.')[-1],
                     operator=op['operatorType'],tasks=len(a['tasks']),drivers=op['totalDrivers'],
                     input_rows=op['inputPositions'],output_rows=op['outputPositions']))
    rowset=[z for z in joinrows if z['source']==name]
    assert sorted(z['input_rows'] for z in rowset if 'Scan' in z['operator'])==[size,15000000]
    assert sum(z['output_rows'] for z in rowset if z['operator']=='LookupJoinOperator')==sum(x[1] for x in r['rows'])
dump('join_stages.csv',joinrows)
extra=[];agg=[]
for folder in ['ranges','indexed']:
    for case in ['plain','ranges']:
        runs=[]
        nreads=1 if case=='plain' else 4
        for tag in ['warm1','warm2','warm3','run1','run2','run3','run4','run5','probe']:
            r,q=query(folder+'/'+tag+'_'+case)
            assert r['rows']==[expected[:3]]
            scan=scan_details(q,workers)
            assert sum(x[0] for x in scan.values())==1500000
            assert sum(x[1] for x in scan.values())==nreads
            row=dict(indexed=folder=='indexed',variant=case,trial=tag,query_id=r['id'],readers=len(scan),
                     scan_drivers=nreads,elapsed_ms=ms(q['queryStats']['elapsedTime']))
            for i in range(1,5):row[f'worker{i}_rows']=scan.get(f'worker{i}',(0,0))[0]
            extra.append(row)
            if tag.startswith('run'): runs.append(row)
        j=int(case=='ranges')
        def delta(suffix,col):
            return read(f'{folder}/pg{j+1}{suffix}.json')[0][col]-read(f'{folder}/pg{j}{suffix}.json')[0][col]
        times=[x['elapsed_ms'] for x in runs]
        agg.append(dict(indexed=folder=='indexed',variant=case,workers_min=min(x['readers'] for x in runs),
                  workers_max=max(x['readers'] for x in runs),median_ms=median(times),min_ms=min(times),max_ms=max(times),
                  probe_seq_scans=delta('',0),probe_seq_rows=delta('',1),
                  probe_idx_scans=delta('_idx',0) if folder=='indexed' else 0,
                  probe_idx_entries=delta('_idx',1) if folder=='indexed' else 0))
dump('range_trials.csv',extra)
dump('range_summary.csv',agg)
for f in sorted(base.rglob('*.json')):
    v=json.loads(f.read_text())
    if isinstance(v,dict) and 'id' in v:
        data,q=query(f.relative_to(base).as_posix()[:-5])
        assert data['finalStatementStats']['state']=='FINISHED'
print('PASS: SF10 scan and Join operators, 12 warm-ups, 20 timed PG comparisons, 4 separate counter probes, matching QueryInfo files.')
print((base/'range_summary.csv').read_text(),(base/'join_stages.csv').read_text(),sep='')
