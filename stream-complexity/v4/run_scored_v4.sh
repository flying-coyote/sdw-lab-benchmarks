#!/usr/bin/env bash
# Scored-run driver, v4 (PRE-REG-stream-complexity-spark-rtm-2026-11-25, "Hardware and clock" and "Stop rules").
# Run-level clock instruments, as the 12-04 v3 replication ran them: the 2-second wall-clock probe
# (../ocsf-vortex-format/clockprobe.py -> clockprobe-2s.tsv) and `chronyc tracking` every 5 minutes (chrony.log)
# run for the whole driver; each trial's CLOCK_MONOTONIC start and end go to trial-windows.tsv, and the void test
# (consecutive probe delta off 2 s by more than 50 ms, or a probe gap over 10 s) is applied per trial afterwards.
# A voided trial is re-run once; two voided runs in a row stop the driver (stop rule 1). A cpuset 0-6 busy median
# above 90 % on a 20x trial stops the driver for the alternating-trial deviation (stop rule 6).
# Usage: v4/run_scored_v4.sh <results_subdir> <phase: 20x|1x|p1> [first_trial_no] [last_trial_no]
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
RSD="$1"; PHASE="$2"; FIRST="${3:-1}"; LAST="${4:-3}"
R="$HERE/results/$RSD"; mkdir -p "$R"
PY="$HERE/../.venv/bin/python3"
LOG="$R/driver-$PHASE.log"
log() { echo "[$(date -u +%FT%TZ)] $*" | tee -a "$LOG"; }
mono() { python3 -c 'import time; print(time.monotonic_ns())'; }

sha256sum -c PRE-REG-stream-complexity-spark-rtm-2026-11-25.md.sha256 >> "$LOG" 2>&1 || { log "prereg hash FAILED"; exit 9; }

taskset -c 0-6 "$PY" -I -B ../ocsf-vortex-format/clockprobe.py "$R/clockprobe-2s-$PHASE.tsv" & PROBE=$!
( while :; do { date -u +%FT%TZ; chronyc tracking; echo; } >> "$R/chrony-$PHASE.log" 2>&1; sleep 300; done ) & CHR=$!
trap 'kill $PROBE $CHR 2>/dev/null' EXIT
sleep 5   # the void test needs a probe sample before the first trial starts

check_trial() {  # $1 label, $2 mono start, $3 mono end -> prints JSON, exit 0 clean / 1 void / 2 untestable
  "$PY" -I -B - "$R/clockprobe-2s-$PHASE.tsv" "$2" "$3" <<'EOF'
import json, sys
sys.path.insert(0, "../ocsf-vortex-format")
import clockprobe as c
s = c.read_probe(sys.argv[1]); r = c.trial_check(s, int(sys.argv[2]), int(sys.argv[3]))
print(json.dumps(r))
if r is None: sys.exit(2)
sys.exit(1 if (r["literal_50ms_flag"] or r["gap_void"]) else 0)
EOF
}

run_one() {  # $1 label; runs the phase's command once through the wrapper, records the window and clock verdict
  local L="$1" m0 m1 rc cv
  m0=$(mono); log "start $L (mono $m0)"
  case "$PHASE" in
    20x) V4_RESULTS_SUBDIR="$RSD" v4/run_wrapped_v4.sh v4/run_trial_v4.sh "$L" 20 >> "$LOG" 2>&1; rc=$? ;;
    1x)  V4_RESULTS_SUBDIR="$RSD" v4/run_wrapped_v4.sh v4/run_trial_v4.sh "$L" 1 >> "$LOG" 2>&1; rc=$? ;;
    p1)  v4/run_wrapped_v4.sh "$PY" v2/faults_v2.py --only P1 --tag scored --results-dir "$RSD" >> "$LOG" 2>&1; rc=$? ;;
  esac
  m1=$(mono); sleep 5   # the void test needs a probe sample at or after the trial end
  cv=$(check_trial "$L" "$m0" "$m1"); local crc=$?
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$L" "$m0" "$m1" "$rc" "$crc" "$cv" >> "$R/trial-windows.tsv"
  log "end $L rc=$rc clock=$crc $cv"
  return $crc
}

[ -s "$R/trial-windows.tsv" ] || printf 'label\tmono_start\tmono_end\trc\tclock_rc(0 clean,1 void,2 untestable)\tclock_check\n' > "$R/trial-windows.tsv"
if [ "$PHASE" = p1 ]; then run_one P1; exit $?; fi
for N in $(seq "$FIRST" "$LAST"); do
  L="$PHASE-$N"
  run_one "$L"; c=$?
  if [ "$c" = 1 ]; then
    log "$L clock-void; re-running once"; mv "$R/$L" "$R/$L-void1" 2>/dev/null
    run_one "$L"; c=$?
    if [ "$c" = 1 ]; then log "STOP: two voided runs in a row ($L), stop rule 1"; exit 7; fi
  fi
  if [ "$PHASE" = 20x ]; then
    med=$(python3 -c "import json;print(json.load(open('$R/$L/samples-summary.json'))['cpu_set_busy_pct']['median'])" 2>/dev/null || echo NA)
    log "$L cpuset 0-6 busy median $med %"
    if [ "$med" != NA ] && awk -v m="$med" 'BEGIN{exit !(m > 90)}'; then log "STOP: stop rule 6 (host contention)"; exit 8; fi
  fi
done
log "phase $PHASE done"
