#!/usr/bin/env bash
# RULING 6 STATISTICS RUN 2026-12-28 orchestrator. Same load/chrony gate as run_quiet.sh (wait while load1 > 1.0, max 300 s).
# Order: clickhouse_iceberg -> clickhouse_native (no statistics) -> ADD + MATERIALIZE STATISTICS -> clickhouse_native
# (statistics) -> StarRocks fresh-container probe on 3 newly created containers. ClickHouse/StarRocks capped at 7 CPUs.
set -u
cd "$(dirname "$0")"
L=logs/ruling6-2026-12-28
stamp() {
  local w=0
  while awk '{exit !($1>1.0)}' /proc/loadavg && [ $w -lt 300 ]; do sleep 15; w=$((w+15)); done
  echo "$(date -u +%FT%TZ) cell=$1 load=$(cut -d' ' -f1-3 /proc/loadavg) waited_s=$w gate_expired=$([ $w -ge 300 ] && echo yes || echo no) chrony_system_time=\"$(chronyc tracking 2>/dev/null | sed -n 's/^System time *: //p')\"" | tee -a $L/stamps.log
}
pass() { stamp "$2"; docker exec drn-lab python -B run_ruling6.py run --arm "$1" --tag "$2" >> "$L/run_$2.log" 2>&1; }
if [ "${SKIP_CH:-0}" != 1 ]; then
  pass clickhouse_iceberg clickhouse_iceberg
  pass clickhouse_native clickhouse_native_nostats
  stamp add_stats; docker exec drn-lab python -B run_ruling6.py add_stats > $L/add_stats.log 2>&1 || { echo "ADD_STATS FAIL" | tee -a $L/run.log; exit 1; }
  pass clickhouse_native clickhouse_native_stats
  docker stop drn-clickhouse >> $L/run.log
fi
for n in 1 2 3; do
  echo "== $(date -u +%FT%TZ) StarRocks fresh container $n" | tee -a $L/run.log
  docker rm -f drn-starrocks >> $L/run.log 2>&1
  docker compose --profile engine-starrocks up -d --force-recreate starrocks >> $L/run.log 2>&1
  docker update --cpus 7 drn-starrocks >/dev/null
  docker inspect -f '{{.Id}} {{.Created}}' drn-starrocks >> $L/sr_containers.log
  until [ "$(docker inspect -f '{{.State.Health.Status}}' drn-starrocks 2>/dev/null)" = "healthy" ]; do sleep 10; done
  sleep 15; stamp "sr_fresh_$n"
  docker exec drn-lab python -B run_ruling6.py sr_fresh --container "c$n" > $L/sr_fresh_c$n.log 2>&1
  docker rm -f drn-starrocks >> $L/run.log 2>&1
done
echo "== $(date -u +%FT%TZ) DONE" | tee -a $L/run.log
