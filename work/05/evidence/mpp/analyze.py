"""Verify every measured query against its raw response and write analysis tables."""
from pathlib import Path
import csv, json, gzip, re, statistics, sys
from collections import defaultdict
from decimal import Decimal

base=Path(__file__).resolve().parent
default=["main"]+(["extra8"] if (base/"data/extra8/records.jsonl").exists() else [])
folders=[base/"data"/n for n in (sys.argv[1:] or default)]
folder=folders[0]
target=base/"results"/folder.name
target.mkdir(parents=True,exist_ok=True)
median=statistics.median

def load(p):
    with (gzip.open(p,"rt",encoding="utf-8") if p.suffix==".gz" else open(p,encoding="utf-8")) as fp:
        return json.load(fp)

def ms(t):
    v,u=re.fullmatch(r"([0-9.]+)([a-zµ]+)",t).groups()
    return round(float(v)*{"ns":1e-6,"us":.001,"µs":.001,"ms":1,"s":1000,"m":60000,"h":3600000}[u],4)

def table(name,rows):
    with (target/name).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

def leaves(s):
    if not s["subStages"]:
        yield s
    for c in s["subStages"]:
        yield from leaves(c)

def arglist(args,name,default):
    if name not in args:
        return default
    start=args.index(name)+1
    end=next((j for j in range(start,len(args)) if args[j].startswith("--")),len(args))
    return list(map(int,args[start:end]))

env=load(folder/"environment.json")
args=env["arguments"]
counts=arglist(args,"--workers",[1,2,4])
scales=arglist(args,"--scales",[1,10,100])
rounds=arglist(args,"--rounds",[5])[0]
seen=set()
groups=defaultdict(list)
reference={}
records=[]
nodes=[]
containers=[]
checks=[]
operators=[]
for additional in folders[1:]:
    more=load(additional/"environment.json")
    assert all(more[k]==env[k] for k in ("image","sql","session","cpu","logical_cores"))
    assert arglist(more["arguments"],"--scales",[1,10,100])==scales
    counts+=arglist(more["arguments"],"--workers",[1,2,4])
counts=sorted(counts)
print("Matrix:",scales,counts,rounds)
assert len(counts)==len(set(counts))
for folder,line in [(d,l) for d in folders for l in (d/"records.jsonl").read_text().splitlines()]:
    rec=json.loads(line)
    n,sf,qid=rec['workers'],rec['sf'],rec['id']
    assert qid not in seen
    seen.add(qid)
    raw=load(folder/"raw"/(qid+".json.gz"))
    info=raw["info"]
    qs=info["queryStats"]
    assert info["queryId"]==qid and info["state"]=="FINISHED" and not info.get("failureInfo")
    assert info["session"]["systemProperties"]["partial_aggregation_strategy"]=="ALWAYS"
    table_name=f"hive.mpp05.orders_sf{sf}" if rec["source"]=="parquet" else f"tpch.sf{sf}.orders"
    sql=(base/"query.sql").read_text().strip().removesuffix(";").replace("tpch.sf10.orders",table_name)
    assert info["query"].strip()==sql
    plan=(folder/f"w{n}sf{sf}.txt").read_text(encoding="utf-8")
    assert all(x in plan for x in (sql, "Aggregate(PARTIAL)", "Aggregate(FINAL)"))
    assert raw["rows"]==rec["rows"]==reference.setdefault(sf,raw["rows"])
    assert [r[0] for r in rec["rows"]]==["F","O","P"]
    config=load(folder/f"nodes{n}.json")
    scan={i[0]:0 for i in config["nodes"] if not i[1]}
    cpu_ns=dict.fromkeys(scan,0)
    splits=dict.fromkeys(scan,0)
    end_ms=dict.fromkeys(scan,0)
    assert len(scan)==n
    assert all(x=="100000 100000" for x in config["cpu_max"].values())
    assert all(x=="2147483648" for x in config["memory_max"].values())
    for stage in leaves(info["outputStage"]):
        for op in stage["latestAttemptExecutionInfo"]["stats"]["operatorSummaries"]:
            operators.append(dict(queryId=qid,SF=sf,workers=n,phase=rec["phase"],round=rec["round"],
                stage=stage["stageId"],operator=op["operatorType"],drivers=op["totalDrivers"],
                input_rows=op["inputPositions"],output_rows=op["outputPositions"]))
        for t in stage["latestAttemptExecutionInfo"]["tasks"]:
            assert t["taskStatus"]["state"]=="FINISHED"
            scan[t["nodeId"]]+=t["stats"]["rawInputPositions"]
            cpu_ns[t["nodeId"]]+=t["stats"]["totalCpuTimeInNanos"]
            splits[t["nodeId"]]+=t["stats"]["totalSplits"]
            end_ms[t["nodeId"]]=max(end_ms[t["nodeId"]], t["stats"]["endTimeInMillis"])
    total=sum(scan.values())
    assert scan==rec["scan"] and total==sf*1500000==qs["rawInputPositions"]
    assert rec["elapsedTime"]==qs["elapsedTime"]
    for node,k in scan.items():
        nodes.append(dict(queryId=qid,SF=sf,workers=n,phase=rec["phase"],round=rec["round"],node=node,
            splits=splits[node],scan_rows=k,share_pct=round(100*k/total,3),leaf_task_cpu_ms=round(cpu_ns[node]/1e6,3),
            ms_before_last_leaf_end=max(end_ms.values())-end_ms[node] if end_ms[node] else ""))
    before,after=raw["before"],raw["after"]
    dt=after["monotonic"]-before["monotonic"]
    usage=[]
    for worker,us in after["cpu_us"].items():
        if not worker.startswith("worker-"):
            continue
        pct=(us-before["cpu_us"][worker])/1e6/dt*100
        usage.append(pct)
        containers.append(dict(queryId=qid,SF=sf,workers=n,phase=rec["phase"],round=rec["round"],
            container=worker,cpu_ms=(us-before["cpu_us"][worker])/1000,quota_used_pct=round(pct,3)))
    assert len(usage)==n and abs(sum(usage)/n-rec["worker_util_pct"])<1e-6
    t=ms(qs["elapsedTime"])
    row=dict(queryId=qid,start_utc=rec["start"],source=rec["source"],SF=sf,workers=n,phase=rec["phase"],round=rec["round"],
        elapsed_ms=t,client_ms=round(rec["client_s"]*1000,2),planning_ms=ms(qs["totalPlanningTime"]),
        cpu_ms=ms(qs["totalCpuTime"]),scan_rows=total,scan_million_rows_s=round(total/t/1000,4),
        assigned_workers=sum(x>0 for x in splits.values()),active_workers=sum(x>0 for x in scan.values()),
        max_worker_share_pct=round(100*max(scan.values())/total,3),
        worker_cpu_pct=round(rec["worker_util_pct"],2),other_cores_est=round(rec["other_cores"],2),
        shuffled=qs["shuffledDataSize"],peak_node_memory=qs["peakNodeTotalMemory"])
    records.append(row)
    if rec["phase"]=="run":
        groups[sf,n].append(row)
summary=[]
for sf in scales:
    data=reference[sf]
    if records[0]["source"]=="parquet":
        manifest=load(base/"data/build"/f"manifest{sf}.json")
        assert load(base/"data/build"/f"readback{sf}.json")["rows"][0][0]==sf*1500000
        assert len(manifest["files"])>0 and manifest["count"][0][0]==sf*1500000
    for status,num,amount in data:
        checks.append(dict(SF=sf,orderstatus=status,orders=num,amount=amount))
    print("SF",sf,"matched",sum(x[1] for x in data),"amount",sum(Decimal(x[2]) for x in data))
    for n in counts:
        arr=groups[sf,n]
        assert sorted(x["round"] for x in arr)==list(range(1,rounds+1))
        warm=[r["round"] for r in records if r["SF"]==sf and r["workers"]==n and r["phase"]=="warm"]
        assert sorted(warm)==([-1,0] if records[0]["source"]=="parquet" else [0])
        timings=[x["elapsed_ms"] for x in arr]
        def med(k): return median(x[k] for x in arr)
        speed=median(x["elapsed_ms"] for x in groups[sf,1])/median(timings) if 1 in counts else None
        m=dict(SF=sf,workers=n,rounds=len(arr),median_ms=median(timings),min_ms=min(timings),max_ms=max(timings),
            speedup=round(speed,5) if speed else "",efficiency_pct=round(speed*100/n,2) if speed else "",
            scan_million_rows_s=med("scan_million_rows_s"),cpu_ms=med("cpu_ms"),planning_ms=med("planning_ms"),
            worker_cpu_pct=med("worker_cpu_pct"),active_min=min(x["active_workers"] for x in arr),
            max_share_median_pct=med("max_worker_share_pct"),other_cores_median=med("other_cores_est"),
            other_cores_max=max(x["other_cores_est"] for x in arr))
        print("SF",sf,"W",n,"times",timings,"speedup",m["speedup"],"CPU%",m["worker_cpu_pct"],"extra",m["other_cores_median"],"max",m["other_cores_max"])
        summary.append(m)
assert len(groups)==len(scales)*len(counts)
table("summary.csv",summary)
table("queries.csv",records)
table("scan_by_worker.csv",nodes)
table("cpu_by_container.csv",containers)
table("answers.csv",checks)
table("leaf_operators.csv",operators)
print(len(seen),"queries verified including warm-ups.",len(summary)*rounds,"timed.")
