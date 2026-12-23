"""Create materialized data once, outside the measurement window."""
from engine import Presto, now, save, Path
import sys

db=Presto()
print(now(),db.ready(4))
root=Path("data/build")
root.mkdir(exist_ok=True,parents=True)
print(db.query("CREATE SCHEMA IF NOT EXISTS hive.mpp05"))
props=db.query("SHOW SESSION")[1]
save(root/"properties.json",props)
known={x[0] for x in props}
opts=",".join(k+"="+v for k,v in [("scale_writers","false"),("task_writer_count","4"),("redistribute_writes","true")] if k in known)
print("Writer settings:",opts)
for sf in map(int,sys.argv[1:] or (1,10,100)):
    name=f"hive.mpp05.orders_sf{sf}"
    sql=f"CREATE TABLE {name} WITH (format='PARQUET') AS SELECT orderkey, custkey, orderdate, orderstatus, totalprice FROM tpch.sf{sf}.orders"
    print(now(),sql)
    qid,rows=db.query(sql,opts)
    stats = db.info(qid)
    save(root/f"sf{sf}.json.gz",stats)
    files = [p for p in Path(f'warehouse/mpp05/orders_sf{sf}').iterdir() if not p.name.startswith(('.','_'))]
    assert files, "Missing Parquet files, verify shared staging directory"
    manifest=dict(id=qid,scale=sf,count=rows,settings=opts,sql=sql,files={p.name:p.stat().st_size for p in files})
    save(root/f"manifest{sf}.json",manifest)
    print(now(),qid,rows,len(files),"files",sum(manifest["files"].values()),"bytes")
    assert int(rows[0][0])==sf*1500000
    check_id,check_rows=db.query(f"SELECT count(*), min(orderkey), max(orderkey), sum(custkey) FROM {name}")
    save(root/f"readback{sf}.json",dict(id=check_id,rows=check_rows))
    print("Readback",check_rows)
    assert check_rows[0][0]==sf*1500000
