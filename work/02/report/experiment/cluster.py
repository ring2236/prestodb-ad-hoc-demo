"""PrestoDB 0.298.1 single-host loopback lab. Start workers progressively."""
import os, sys, time, signal, subprocess
from pathlib import Path
from seed import out
lab=Path(os.environ['LAB']).resolve()
home=Path(os.environ['PRESTO_HOME']).resolve()
java=Path(os.environ['JAVA_HOME'])/'bin/java'
secret=Path(os.environ['PGSECRET']).read_text().strip()
jvm=['-server','-Xmx2G','-XX:ActiveProcessorCount=2','-XX:+UseG1GC','-XX:+ExitOnOutOfMemoryError',
     '-Djdk.attach.allowAttachSelf=true','-Duser.timezone=UTC','-Djava.net.preferIPv4Stack=true','-DsocksProxyHost=','-DsocksNonProxyHosts=localhost|127.*|[::1]','-Dhttp.nonProxyHosts=localhost|127.*|[::1]','-Djava.rmi.server.hostname=127.0.0.1']
def start(i):
    node=f'worker{i}' if i else 'coordinator'
    d=lab/node
    cat=d/'etc/catalog'
    cat.mkdir(exist_ok=True,parents=True)
    (d/'plugin').mkdir(exist_ok=True)
    for name in ['tpch','postgresql']:
        link=d/'plugin'/name
        assert (home/'plugin'/name).is_dir()
        if not link.exists(): link.symlink_to(home/'plugin'/name, target_is_directory=True)
    settings={'node.environment':'lab02','node.id':node,'node.bind-ip':'127.0.0.1',
              'node.internal-address':'127.0.0.1','node.external-address':'127.0.0.1',
              'http-server.http.port':str(28080+i),'discovery.uri':'http://127.0.0.1:28080',
              'coordinator':'false' if i else 'true'}
    if not i:
        settings.update({'discovery-server.enabled':'true','node-scheduler.include-coordinator':'false'})
    (d/'etc/config.properties').write_text(''.join(f'{k}={v}\n' for k,v in settings.items()))
    (cat/'tpch.properties').write_text('connector.name=tpch\ntpch.splits-per-node=4\n')
    (cat/'tpch1.properties').write_text('connector.name=tpch\ntpch.splits-per-node=1\n')
    (cat/'pg.properties').write_text('connector.name=postgresql\nconnection-url=jdbc:postgresql://127.0.0.1:25432/presto02\nconnection-user=demo\nconnection-password='+secret+'\n')
    cmd=[java,*jvm,'-Dconfig=etc/config.properties','-cp',str(home/'lib/*'),'com.facebook.presto.server.PrestoServer']
    with (d/'server.log').open('w') as log:
        proc=subprocess.Popen(cmd,cwd=d,stdout=log,stderr=subprocess.STDOUT)
    (d/'pid').write_text(str(proc.pid))
    print('Starting',node,proc.pid,flush=True)
    return proc
if __name__=='__main__':
    os.umask(0o077)
    procs=[]
    def end(*args): raise SystemExit
    signal.signal(signal.SIGTERM,end)
    try:
        while not (lab/'stop.cluster').exists():
            for p in procs:
                if p.poll() is not None: raise RuntimeError(f'Node {p.pid} exited with {p.returncode}')
            n=int((lab/'workers').read_text())
            assert n in (1,2,4)
            while len(procs)<=n:
                procs.append(start(len(procs)))
            time.sleep(1)
    finally:
        for p in procs:
            if p.poll() is None: p.terminate()
        for p in procs: p.wait(timeout=60)
