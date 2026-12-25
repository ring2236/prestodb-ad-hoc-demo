"""Capture comparable statements and full QueryInfo, without relying on a UI counter."""
from seed import connect, out, sql
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from urllib.parse import urlsplit
from time import monotonic, sleep
import os, json, gzip, sys, ctypes, platform, subprocess
lab=Path(os.environ['LAB'])
opener=build_opener(ProxyHandler({}))
headers={'X-Presto-User':'demo', 'X-Presto-Source':'lab02'}
def fetch(path,body=None):
    req=Request('http://127.0.0.1:28080'+path,data=body,headers=headers)
    with opener.open(req, timeout=180) as r: return json.load(r)
def write(name,obj):
    path=out/name
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def proc_ns():
    # macOS RUSAGE_INFO_V0 begins with UUID, user and system time in Mach ticks.
    if platform.system()!='Darwin': return {}
    lib=ctypes.CDLL('/usr/lib/libproc.dylib')
    tb=(ctypes.c_uint32*2)()
    assert ctypes.CDLL(None).mach_timebase_info(ctypes.byref(tb))==0
    result={}
    for node in sorted(lab.glob('worker[1-4]/pid')):
        buf=(ctypes.c_uint64*64)()
        if lib.proc_pid_rusage(int(node.read_text()),0,ctypes.byref(buf))!=0:
            raise RuntimeError('Could not read CPU counters')
        result[node.parent.name]=(buf[2]+buf[3])*tb[0]//tb[1]
    return result
def query(text,name=None):
    before=proc_ns()
    start=monotonic()
    page=fetch('/v1/statement',text.encode())
    rows=[]
    while True:
        if 'error' in page: raise RuntimeError((page['id'],page['error']['message']))
        rows.extend(page.get('data',[]))
        if not page.get('nextUri'): break
        if monotonic()-start > 360: raise TimeoutError(page['id'])
        u=urlsplit(page['nextUri'])
        page=fetch(u.path+('?'+u.query if u.query else ''))
    wall=monotonic()-start
    after=proc_ns()
    if name:
        qid=page['id']
        for _ in range(50):
            info=fetch('/v1/query/'+qid)
            if info['state']=='FINISHED' and info.get('finalQueryInfo',True): break
            sleep(.1)
        assert info['state']=='FINISHED',qid
        data={'id':qid,'sql':text,'rows':rows,'clientSeconds':wall,
              'workerCpuNsBefore':before,'workerCpuNsAfter':after,'finalStatementStats':page['stats']}
        write(name+'.json',data)
        raw=out/'raw'
        raw.mkdir(exist_ok=True)
        (raw/(qid+'.json.gz')).write_bytes(gzip.compress(json.dumps(info,ensure_ascii=False).encode(),mtime=0))
        print(name,qid,info['queryStats']['elapsedTime'],str(rows)[:125],flush=True)
    return rows
def ready(n):
    (lab/'workers').write_text(str(n))
    nodes='SELECT node_id, http_uri, node_version, coordinator, state FROM system.runtime.nodes ORDER BY node_id'
    for _ in range(100):
        try:
            found=query(nodes)
            if len(found)==n+1 and all(x[2].split('-')[0]=='0.298.1' and x[4]=='active' for x in found) and sum(x[3] for x in found)==1:
                assert {x[0] for x in found}=={'coordinator',*[f'worker{i+1}' for i in range(n)]}
                write(f'nodes-{n}.json',found)
                print('Active',found,flush=True)
                return
        except (OSError,RuntimeError) as e:
            if _%10==0: print(str(e)[:150], flush=True)
        sleep(1)
    raise TimeoutError('Worker count not reached')
def prepare():
    ready(1)
    pg=connect()
    if not pg.run("SELECT to_regclass('orders_sf1')")[0][0]:
        assert query(sql('copy'),'prepare/copy')==[[1500000]]
    pg.run('ANALYZE orders_sf1')
    tally=pg.run('SELECT count(*),sum(orderkey)::bigint,sum(custkey)::bigint,count(DISTINCT orderkey) FROM orders_sf1')
    assert tally[0][0]==tally[0][3]==1500000
    write('prepare/pg_counts.json',tally)
    pg.close()
    for k,t in tables.items():
        rows=query(sql('scan').format(table=t),'prepare/'+k)
        assert rows==[tally[0][:3]]
    write('prepare/host.json',{'system':platform.system(),'architecture':platform.machine(),
      'macOS':platform.mac_ver()[0],'cpu':subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),
      'cores':os.cpu_count(),'memory_bytes':int(subprocess.check_output(['sysctl','-n','hw.memsize'])),
      'java':subprocess.run([os.environ['JAVA_HOME']+'/bin/java','-version'],capture_output=True,text=True).stderr})
def demo():
    pg=connect()
    text=sql('a')
    keycounts=query("SELECT custkey, count(*) FROM tpch.tiny.orders WHERE orderdate >= DATE '1995-01-01' AND custkey IN (1,2,4) GROUP BY 1 ORDER BY 1",'change/by_customer')
    assert keycounts==[[1,6],[2,5],[4,21]]
    def state(tag):
        pgrows=pg.run('SELECT custkey,customer_group FROM customer_groups ORDER BY custkey')
        assert pgrows==query('SELECT custkey,customer_group FROM pg.public.customer_groups ORDER BY custkey','change/list_'+tag)
        return query(text,'change/'+tag)
    before=state('before')
    assert before==[['enterprise',21],['retail',11]]
    try:
        assert pg.run(sql('reassign'))==[[1,'enterprise']]
        changed=state('changed')
        assert changed==[['enterprise',27],['retail',5]]
    finally:
        assert pg.run(sql('restore'))==[[1,'retail']]
    assert state('restored')==before
    pg.close()
def scale():
    for k in [10000,500000]:
        name=f'groups_{k//1000}k'
        text=sql('scale').format(list=name)
        check=sql('check_scale').format(n=k)
        rows=query(text,'large/'+name)
        assert rows==query(check,'large/'+name+'_check')
        query('EXPLAIN (TYPE DISTRIBUTED) '+text,'large/'+name+'_plan')
tables={'tpch':'tpch.sf1.orders','pg':'pg.public.orders_sf1','tpch1':'tpch1.sf1.orders'}
def run(n):
    ready(n)
    expected=[json.loads((out/'prepare/pg_counts.json').read_text())[0][:3]]
    folder=f'w{n}/'
    kinds=['tpch','pg'] if n!=4 else ['tpch','pg','tpch1']
    for k in kinds:
        statement=sql('scan').format(table=tables[k])
        query('EXPLAIN (TYPE DISTRIBUTED) '+statement, folder+'plan_'+k)
    for i in range(-2,6):
        order=kinds if i%2 else kinds[::-1]
        for k in order:
            statement=sql('scan').format(table=tables[k])
            tag='warm'+str(i+3) if i<=0 else 'run'+str(i)
            assert query(statement,folder+tag+'_'+k)==expected
    for k in kinds:
        query('EXPLAIN ANALYZE '+sql('scan').format(table=tables[k]),folder+'analyze_'+k)
if __name__=='__main__':
    for cmd in sys.argv[1:]:
        if cmd in ['1','2','4']: run(int(cmd))
        else: {'prepare':prepare,'demo':demo,'scale':scale}[cmd]()
