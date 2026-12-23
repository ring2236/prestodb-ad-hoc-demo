"""Small PrestoDB client for the isolated 05 project. Python >= 3.10, Docker Compose v2."""
import gzip, json, os, subprocess, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener
from urllib.parse import urlsplit

def shell(*args):
    return subprocess.check_output(args, text=True).strip()

def compose(*args):
    if not os.environ.get("COMPOSE_PROJECT_NAME", "").startswith("presto05mpp-"):
        raise RuntimeError("Use a dedicated COMPOSE_PROJECT_NAME beginning with presto05mpp-")
    return shell("docker", "compose", *args)

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fn = gzip.open if path.suffix == ".gz" else open
    with fn(path, "wt", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)

class Presto:
    def __init__(self):
        self.origin = 'http://' + compose("port", "coordinator", "8080")
        self.opener = build_opener(ProxyHandler({}))
        self.timeout = int(os.getenv("QUERY_TIMEOUT","1800"))

    def fetch(self, path, body=None, session=""):
        headers = {"X-Presto-User":"demo", "X-Presto-Source":"mpp05"}
        if session:
            headers["X-Presto-Session"] = session
        with self.opener.open(Request(self.origin+path,body,headers),timeout=60) as r:
            return json.load(r)

    def query(self, sql, session=""):
        started = time.monotonic()
        page = self.fetch("/v1/statement",sql.strip().removesuffix(";").encode(),session)
        rows = []
        while True:
            if "error" in page:
                raise RuntimeError((page["id"],page["error"]["message"]))
            rows.extend(page.get("data") or [])
            if not page.get("nextUri"):
                return page["id"], rows
            if time.monotonic()-started > self.timeout:
                raise TimeoutError(page["id"])
            url = urlsplit(page["nextUri"])
            page = self.fetch(url.path + ("?"+url.query if url.query else ""))

    def info(self,qid):
        for i in range(20):
            data = self.fetch("/v1/query/"+qid)
            if data["state"] == "FINISHED":
                return data
            time.sleep(.1)
        raise RuntimeError((qid,data["state"]))

    def ready(self,n):
        until = time.monotonic()+220
        problem = "not ready"
        while time.monotonic()<until:
            try:
                rows = self.query("SELECT node_id,coordinator,state,node_version FROM system.runtime.nodes ORDER BY node_id")[1]
                active = [x for x in rows if x[2].lower()=="active"]
                if len(active)==n+1 and sum(x[1] for x in active)==1:
                    return active
                problem = rows
            except Exception as ex:
                problem = str(ex)
            time.sleep(2)
        raise RuntimeError(problem)
