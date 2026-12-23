"""Run the MPP experiment, keeping Presto query snapshots for independent audit."""
from engine import Presto, compose, shell, now, save, Path, time, os, json
import argparse
import sys

parser=argparse.ArgumentParser()
parser.add_argument("--workers", type=int, nargs="+", default=[1,2,4])
parser.add_argument("--scales", type=int, nargs="+", default=[1,10,100])
parser.add_argument("--rounds", type=int, default=5)
parser.add_argument("--source",choices=["parquet","tpch"],default="parquet")
parser.add_argument("--label",default="main")
parser.add_argument("--use-current",action="store_true",help="Reuse an already running cluster for first worker count")
args=parser.parse_args()
assert all(n>0 for n in args.workers+args.scales)
out = Path("data") / args.label
out.mkdir(parents=True)
base=Path("query.sql").read_text().strip().removesuffix(";")
session="partial_aggregation_strategy=ALWAYS"
expected={}

def query(sf):
    table=f"hive.mpp05.orders_sf{sf}" if args.source=="parquet" else f"tpch.sf{sf}.orders"
    return base.replace("tpch.sf10.orders",table)

def scan_tasks(stage):
    # This single-table query reads the source only in leaf tasks.
    # Intermediate task input counts also include the exchanged rows.
    if not stage["subStages"]:
        yield from stage["latestAttemptExecutionInfo"]["tasks"]
    for child in stage["subStages"]:
        yield from scan_tasks(child)

def cgroups():
    ids=compose("ps","-q").splitlines()
    nodes=json.loads(shell("docker","inspect",*ids))
    result={}
    for node in nodes:
        file = Path(f"/proc/{node['State']['Pid']}/cgroup")
        path=next(x.split("::",1)[1] for x in file.read_text().splitlines() if x.startswith("0::"))
        root=Path("/sys/fs/cgroup")/path.lstrip("/")
        assert root!=Path("/sys/fs/cgroup") and (root/"cpu.stat").exists()
        result[node["Name"].split("-")[-2]+"-"+node["Name"].split("-")[-1]]=root
    return result

def sample(groups):
    ticks=list(map(int,Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    cpu={k:int((p/"cpu.stat").read_text().splitlines()[0].split()[1]) for k,p in groups.items()}
    return dict(cpu_us=cpu,ticks=ticks,monotonic=time.monotonic(),load=os.getloadavg(),
                mem_available_kib=int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0]))

def await_capacity():
    # Start each new cluster with headroom, without filtering any observations.
    for _ in range(90):
        a=sample({})
        time.sleep(2)
        b=sample({})
        ticks=[x-y for x,y in zip(b["ticks"],a["ticks"])]
        if (ticks[3]+ticks[4])/sum(ticks)>.5 and b["mem_available_kib"]>8*1024**2:
            return
        print(now(),"waiting for CPU and memory before starting cluster")
        time.sleep(4)
    raise RuntimeError("Host lacks spare resources")

def result(sf,n,phase,r):
    start=now()
    a=sample(groups)
    qid,rows=db.query(query(sf),session)
    b=sample(groups)
    info=db.info(qid)
    rows=sorted(rows)
    save(out/f"raw/{qid}.json.gz",dict(start=start,rows=rows,before=a,after=b,info=info))
    dt=b["monotonic"]-a["monotonic"]
    cores={k:(v-a["cpu_us"][k])/1e6/dt for k,v in b["cpu_us"].items()}
    wcores=sum(v for k,v in cores.items() if k.startswith("worker"))
    ticks=[x-y for x,y in zip(b["ticks"],a["ticks"])]
    busy=(1-(ticks[3]+ticks[4])/sum(ticks))*os.cpu_count()
    bynode={x[0]:0 for x in nodes if not x[1]}
    for t in scan_tasks(info["outputStage"]):
        if t["taskStatus"]["state"]!="FINISHED": raise RuntimeError("Task failed")
        bynode[t["nodeId"]]+=t["stats"]["rawInputPositions"]
    qs=info["queryStats"]
    assert int(qs["rawInputPositions"])==sum(bynode.values())==1500000*sf, (qs["rawInputPositions"],bynode)
    assert len(rows)==3 and rows==expected.setdefault(sf,rows), (qid,rows)
    used=sum(v>0 for v in bynode.values())
    line=dict(workers=n,sf=sf,phase=phase,round=r,id=qid,start=start,
              client_s=dt,rows=rows,scan=bynode,active_scan_workers=used,worker_cores=wcores,
              host_busy_cores=busy,other_cores=busy-sum(cores.values()),
              worker_util_pct=wcores/n*100,source=args.source)
    for k in ("elapsedTime","executionTime","totalPlanningTime","totalCpuTime","rawInputPositions","rawInputDataSize",
              "shuffledDataSize","shuffledPositions","peakNodeTotalMemory","peakUserMemoryReservation","queuedTime"):
        line[k]=qs.get(k)
    with (out/"records.jsonl").open("a") as f:
        f.write(json.dumps(line)+"\n")
    print(now(),phase,r,"SF",sf,"W",n,"active",used,"elapsed",line["elapsedTime"],
          "cpu",line["totalCpuTime"],"other cores",round(line["other_cores"],1),"rows",list(bynode.values()))


save(out/"environment.json",dict(start=now(),arguments=sys.argv,session=session,sql=base,
     platform=shell("uname","-srmo"),cpu=next(x.split(":")[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),
     logical_cores=os.cpu_count(),mem_kib=Path("/proc/meminfo").read_text().splitlines()[0],
     image=shell("docker","image","inspect","prestodb/presto:0.298.1","--format","{{.Id}}"),
     docker=shell("docker","version","--format","{{.Server.Version}}"),compose=compose("version")))
for idx,n in enumerate(args.workers):
    await_capacity()
    if not (args.use_current and idx==0):
        print(now(),"starting",n,"worker(s)")
        compose("up","-d","--force-recreate","--scale",f"worker={n}")
    db=Presto()
    nodes=db.ready(n)
    groups=cgroups()
    assert len(groups)==n+1
    save(out/f"nodes{n}.json",dict(nodes=nodes,cpu_max={k:(p/"cpu.max").read_text().strip() for k,p in groups.items()},
                                    memory_max={k:(p/"memory.max").read_text().strip() for k,p in groups.items()}))
    for sf in args.scales:
        qid,plan = db.query("EXPLAIN (TYPE DISTRIBUTED) "+query(sf),session)
        assert "Aggregate(PARTIAL)" in plan[0][0] and "Aggregate(FINAL)" in plan[0][0]
        (out/f"w{n}sf{sf}.txt").write_text(f"{qid}\n{query(sf)}\n{plan[0][0]}")
    for sf in args.scales:
        result(sf,n,"warm",0)
    if args.source=="parquet":
        for sf in args.scales:
            result(sf,n,"warm",-1)
    for r in range(1,args.rounds+1):
        # Rotate the ordering to spread time effects across sizes.
        j=(r-1)%len(args.scales)
        for sf in args.scales[j:]+args.scales[:j]:
            result(sf,n,"run",r)
    assert db.ready(n)==nodes
    print(now(),"verified",n)
print(now(),"DONE",expected)
