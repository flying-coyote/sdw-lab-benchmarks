#!/usr/bin/env bash
# STREAM-COMPLEXITY v4 clean trial (PRE-REG-stream-complexity-spark-rtm-2026-11-25): arms B, S and P
# concurrently on one shared replay clock, 10 s moving-parts sampler with a CPU reading over cpuset 0-6,
# three-arm answer-equality gate, per-arm window-close latency, raw P topic dump. Derived from
# v3/run_trial_v3.sh with R replaced by P. Usage: v4/run_trial_v4.sh <label> [replay_factor]
# Writes everything under results/${V4_RESULTS_SUBDIR}/<label>/ (no default: a scored vs smoke dir must be named).
# The cpuset enforcer and taskset live in the wrapper (v4/run_wrapped_v4.sh), outside this file.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
LABEL="$1"; RF="${2:-20}"
RSD="${V4_RESULTS_SUBDIR:?set V4_RESULTS_SUBDIR (e.g. v4-smoke-2026-12-06)}"
IDLE="$(python3 -c "print(6 if float('$RF') >= 20 else 30)")"
PY="$HERE/../.venv/bin/python3"
OUT="$HERE/results/$RSD/$LABEL"
B_IN="$HERE/data/v4_b_in"
rm -rf "$OUT" "$B_IN"; mkdir -p "$OUT" "$B_IN"
PIDS=()
cleanup() {
  for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null || true; done
  ( cd spark && docker compose down -v ) >/dev/null 2>&1 || true   # P first: it joins S's network as external
  ( cd streaming && docker compose down -v ) >/dev/null 2>&1 || true
}
trap cleanup EXIT
log() { echo "[$(date -u +%H:%M:%S)] $*"; }

log "fresh state"
( cd spark && docker compose down -v ) >/dev/null 2>&1 || true
( cd streaming && docker compose down -v ) >/dev/null 2>&1 || true

log "S up"
( cd streaming && docker compose up -d ) >/dev/null 2>&1
for svc in smx-kafka smx-jobmanager; do
  for _ in $(seq 1 90); do [ "$(docker inspect -f '{{.State.Health.Status}}' $svc 2>/dev/null)" = healthy ] && break; sleep 2; done
done
for _ in $(seq 1 60); do [ "$(docker inspect -f '{{.State.Running}}' smx-taskmanager 2>/dev/null)" = true ] && break; sleep 2; done
bash streaming/submit_flink_job.sh > "$OUT/flink-submit.log" 2>&1

log "P up"
( cd spark && docker compose up -d ) > "$OUT/spark-up.log" 2>&1
[ -n "${SMX_AFTER_UP:-}" ] && eval "$SMX_AFTER_UP"   # wrapper hook: apply the cpuset cap before P does any work
# P is ready once its first RTM batch is planned (offsets/0 exists); replay starts after this
for _ in $(seq 1 120); do docker exec smx-spark test -e /checkpoints/rtm/offsets/0 2>/dev/null && break; sleep 1; done
docker exec smx-spark test -e /checkpoints/rtm/offsets/0 || { log "P never planned a batch"; docker logs smx-spark > "$OUT/spark-startup-fail.log" 2>&1; exit 3; }

log "sinks + B job + sampler"
"$PY" spark/consume_alerts_spark.py --out-file "$OUT/alerts-spark.jsonl" --state-file "$OUT/.spark_state.json" \
  --idle-timeout 100000 --stop-file "$OUT/.p-stop" > "$OUT/spark-consumer.log" 2>&1 & PIDS+=($!); P_CONS=$!
"$PY" streaming/consume_alerts.py --out-file "$OUT/alerts-stream.jsonl" --state-file "$OUT/.stream_state.json" \
  --idle-timeout 100000 --stop-file "$OUT/.s-stop" > "$OUT/stream-consumer.log" 2>&1 & PIDS+=($!); S_CONS=$!
"$PY" batch/batch_job.py --in-dir "$B_IN" --out-file "$OUT/alerts-batch.jsonl" --state-file "$B_IN/.batch_state.json" \
  --poll-interval 5 --max-idle-ticks "$IDLE" --quiet & PIDS+=($!); B_JOB=$!
"$PY" v2/sampler.py --arms B,S,P --out "$OUT/samples.jsonl" --stop-file "$OUT/.sampler-stop" --b-in "$B_IN" --cpu-set 0-6 \
  > "$OUT/sampler.log" 2>&1 & PIDS+=($!); SAMPLER=$!
"$PY" v3/clock_watch.py --out "$OUT/clock-steps.jsonl" --stop-file "$OUT/.sampler-stop" --threshold 0.1 & PIDS+=($!); CLOCK=$!

RS="$(python3 -c 'import time; print(time.time() + 5)')"
echo "$RS" > "$OUT/replay_start_epoch"
log "replay start epoch $RS factor ${RF}x"
"$PY" batch/land_microbatches.py --out-dir "$B_IN" --replay-factor "$RF" --replay-start-epoch "$RS" --quiet & PIDS+=($!); L1=$!
"$PY" streaming/producer.py --replay-factor "$RF" --replay-start-epoch "$RS" --quiet & PIDS+=($!); PROD=$!

wait "$L1" "$PROD"; log "all replayers finished"
wait "$B_JOB"; log "B drained"
topic_end() { docker exec smx-kafka /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic "$1" 2>/dev/null | awk -F: '{s+=$NF} END {print s+0}'; }
for T in smx-alerts smx-alerts-spark; do
  prev=-1; stable=0
  while [ "$stable" -lt 3 ]; do
    sleep 15; cur=$(topic_end "$T")
    if [ "$cur" = "$prev" ]; then stable=$((stable+1)); else stable=0; fi; prev="$cur"
  done
  echo "$T $prev" >> "$OUT/raw-end-offsets.txt"
done
echo "{\"smx_alerts_end_offset\": $(grep '^smx-alerts ' "$OUT/raw-end-offsets.txt" | awk '{print $2}'), \"smx_alerts_spark_end_offset\": $(grep '^smx-alerts-spark ' "$OUT/raw-end-offsets.txt" | awk '{print $2}')}" > "$OUT/stream-raw.json"
touch "$OUT/.s-stop" "$OUT/.p-stop"
wait "$S_CONS"; wait "$P_CONS"; log "sinks drained"
# raw P topic, in log order, with a throwaway group (splits update re-emissions from raw duplicates in score_v4)
docker exec smx-kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic smx-alerts-spark \
  --from-beginning --timeout-ms 8000 --group "smx-rawdump-$$" > "$OUT/alerts-spark-raw.jsonl" 2>/dev/null || true
touch "$OUT/.sampler-stop"; wait "$SAMPLER" || true; wait "$CLOCK" || true
PIDS=()

set +e
"$PY" v2/compare4.py --arm B="$OUT/alerts-batch.jsonl" --arm S="$OUT/alerts-stream.jsonl" \
  --arm P="$OUT/alerts-spark.jsonl" --out "$OUT/compare.json"
GATE=$?
set -e
"$PY" v2/latency4.py --arm B="$OUT/alerts-batch.jsonl" --arm S="$OUT/alerts-stream.jsonl" \
  --arm P="$OUT/alerts-spark.jsonl" \
  --replay-start-epoch "$RS" --replay-factor "$RF" --out "$OUT/latency.json"
"$PY" v4/score_v4.py --trial "$OUT" > "$OUT/score-v4.txt" 2>&1 || true
log "trial $LABEL done, gate exit $GATE"
exit "$GATE"
