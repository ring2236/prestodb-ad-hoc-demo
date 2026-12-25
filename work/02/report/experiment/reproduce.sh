#!/bin/bash
# From the experiment/ directory on macOS. Uses a new lab, never the existing DB.
set -euo pipefail
cd "$(dirname "$0")"
: "${PRESTO_HOME:?Set PRESTO_HOME to presto-server-0.298.1}"
: "${JAVA_HOME:?Set JAVA_HOME to the JDK 17 home}"
: "${PGBIN:?Set PGBIN to the PostgreSQL 16 bin directory}"
umask 077
export PYTHONDONTWRITEBYTECODE=1
export LAB="$(mktemp -d /private/tmp/presto02.XXXXXXXX)"
export RESULTS="$LAB/results"
export PGSECRET="$LAB/pgsecret"
echo "New test directory $LAB"
python3 -c 'import pg8000, socket; ss=[socket.socket() for _ in range(6)]; [s.bind(("127.0.0.1",port)) for s,port in zip(ss,[25432,28080,28081,28082,28083,28084])]'
openssl rand -hex 16 > "$PGSECRET"
"$PGBIN/initdb" --username=demo --pwfile="$PGSECRET" -A scram-sha-256 -E UTF8 --locale=C -D "$LAB/pgdata"
"$PGBIN/pg_ctl" -D "$LAB/pgdata" -l "$LAB/pg.log" -o "-h 127.0.0.1 -p 25432 -k $LAB -c max_parallel_workers_per_gather=0" -w start
function close_presto_experiment() {
    touch "$LAB/stop.cluster"
    if [ -n "${LAB_PID:-}" ]; then wait "$LAB_PID" || true; fi
    "$PGBIN/pg_ctl" -D "$LAB/pgdata" -m fast -w stop
    echo "Saved under $RESULTS"
}
trap close_presto_experiment EXIT
python3 seed.py
echo 1 > "$LAB/workers"
python3 -u cluster.py &
LAB_PID=$!
python3 -u measure.py prepare
python3 -u measure.py 1 2 demo scale 4
python3 -u ranges.py
python3 -u ranges.py --index
python3 verify.py "$RESULTS"
