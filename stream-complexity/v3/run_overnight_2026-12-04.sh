#!/usr/bin/env bash
# Overnight wrapper for the v3 chrony-clean replication (PREREGISTRATION-2026-12-03-ADDENDUM-CHRONY-REPLICATION.md).
# Gates: chrony offset < 10 ms and MemAvailable >= 20 GB, else exit before anything starts.
# Caps: cpuset 0-6 on every smx-* container (re-applied every 5 s, because run_trial_v3.sh recreates the
# stack per trial and a one-time update would be lost) and taskset -c 0-6 on the host harness processes.
# 5-minute `chronyc tracking` to the results dir. All containers stopped at exit.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
export V3_RESULTS_SUBDIR="v3-rep2-2026-12-04"
OUT="$HERE/results/$V3_RESULTS_SUBDIR"
MAX_OFFSET_S="0.010"; MIN_FREE_GB=20; CPUSET="0-6"
log() { echo "[$(date -u +%FT%TZ)] $*"; }

offset_s() { chronyc tracking 2>/dev/null | awk '/^System time/ {print $4}'; }
offset_ok() { # args: offset in seconds; fails on empty, non-numeric or >= 10 ms
  [ -n "$1" ] && awk -v o="$1" -v m="$MAX_OFFSET_S" 'BEGIN{exit !(o ~ /^[0-9.]+$/ && o < m)}'; }

OFF="$(offset_s)"
if ! offset_ok "$OFF"; then echo "REFUSE: chrony offset '${OFF:-unreadable}' s is not under $MAX_OFFSET_S s" >&2; exit 2; fi
FREE_GB="$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)"
if [ "${FREE_GB:-0}" -lt "$MIN_FREE_GB" ]; then echo "REFUSE: MemAvailable ${FREE_GB:-?} GB < $MIN_FREE_GB GB" >&2; exit 3; fi
if [ -e "$OUT/scored-status.txt" ]; then echo "REFUSE: $OUT already has results (no re-runs; pick a new dated dir)" >&2; exit 4; fi
docker info >/dev/null 2>&1 || { echo "REFUSE: docker not reachable" >&2; exit 5; }

mkdir -p "$OUT"
BG=()
stop_all() {
  for p in "${BG[@]}"; do kill "$p" 2>/dev/null || true; done
  ( cd streaming && docker compose down -v ) >/dev/null 2>&1 || true
  ( cd risingwave && docker compose down -v ) >/dev/null 2>&1 || true
  ids="$(docker ps -q --filter 'name=smx-')"; [ -n "$ids" ] && docker stop $ids >/dev/null 2>&1
  log "all smx-* containers stopped" >> "$OUT/overnight.log"
}
trap stop_all EXIT

{ log "start; free ${FREE_GB} GB; cpuset $CPUSET; offset $OFF s"; chronyc tracking; } >> "$OUT/chrony.log" 2>&1
echo "start $(date -u +%FT%TZ) cpuset=$CPUSET free_gb=$FREE_GB" > "$OUT/overnight.log"

# hourly clock log; a reading at or above 10 ms is flagged (trials overlapping it are void per the addendum)
( while :; do sleep 300; o="$(offset_s)"
    { log "5-min offset ${o:-unreadable} s"; chronyc tracking; } >> "$OUT/chrony.log" 2>&1
    offset_ok "$o" || echo "$(date -u +%FT%TZ) CLOCK-GATE-BREACH offset ${o:-unreadable}" >> "$OUT/clock-breach.txt"
  done ) & BG+=($!)

# cpuset enforcer: containers are recreated per trial, so re-apply to any smx-* container not on the cap
( while :; do
    for c in $(docker ps -q --filter 'name=smx-'); do
      cur="$(docker inspect -f '{{.HostConfig.CpusetCpus}}' "$c" 2>/dev/null)"
      [ "$cur" = "$CPUSET" ] || { docker update --cpuset-cpus "$CPUSET" "$c" >/dev/null 2>&1 \
        && echo "$(date -u +%FT%TZ) cpuset $CPUSET -> $(docker inspect -f '{{.Name}}' "$c")" >> "$OUT/cpuset.log"; }
    done; sleep 5
  done ) & BG+=($!)

log "running run_scored_v3.sh into results/$V3_RESULTS_SUBDIR" | tee -a "$OUT/overnight.log"
taskset -c "$CPUSET" bash v3/run_scored_v3.sh >> "$OUT/overnight.log" 2>&1
RC=$?
{ log "end exit $RC"; chronyc tracking; } >> "$OUT/chrony.log" 2>&1
echo "end $(date -u +%FT%TZ) exit $RC" >> "$OUT/overnight.log"
exit "$RC"
