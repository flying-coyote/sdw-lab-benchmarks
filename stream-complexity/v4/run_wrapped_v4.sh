#!/usr/bin/env bash
# Wrapper for one v4 trial or any v4 command (PRE-REG-stream-complexity-spark-rtm-2026-11-25, "Hardware and clock"):
# refuses inside 06:00-07:30Z, refuses unless chrony reads under 10 ms (SMX_SKIP_CLOCK_GATE=1 for smoke only,
# recorded in the output), holds every smx-* container to cpuset 0-6 (re-applied every 5 s, and on demand via
# $SMX_AFTER_UP) and runs the command under taskset -c 0-6. Usage: v4/run_wrapped_v4.sh <command...>
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
CPUSET="0-6"
HM="$(date -u +%H%M)"
if [ "$HM" -ge 0600 ] && [ "$HM" -lt 0730 ]; then echo "REFUSE: $(date -u +%H:%MZ) is inside the 06:00-07:30Z no-start window" >&2; exit 6; fi
OFF="$(chronyc tracking 2>/dev/null | awk '/^System time/ {print $4}')"
if [ "${SMX_SKIP_CLOCK_GATE:-0}" = 1 ]; then echo "clock gate SKIPPED (smoke only); chrony System time offset '${OFF:-unreadable}' s"
elif ! { [ -n "$OFF" ] && awk -v o="$OFF" 'BEGIN{exit !(o ~ /^[0-9.]+$/ && o < 0.010)}'; }; then
  echo "REFUSE: chrony offset '${OFF:-unreadable}' s is not under 0.010 s" >&2; exit 2; fi
cap_all() { for c in $(docker ps -q --filter 'name=smx-'); do
    [ "$(docker inspect -f '{{.HostConfig.CpusetCpus}}' "$c" 2>/dev/null)" = "$CPUSET" ] \
      || docker update --cpuset-cpus "$CPUSET" "$c" >/dev/null 2>&1; done; }
export SMX_AFTER_UP="cap_all"; export -f cap_all; export CPUSET
( while :; do cap_all; sleep 5; done ) & EN=$!
trap 'kill $EN 2>/dev/null' EXIT
taskset -c "$CPUSET" "$@"
