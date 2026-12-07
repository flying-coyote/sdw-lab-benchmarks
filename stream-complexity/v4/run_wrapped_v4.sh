#!/usr/bin/env bash
# Wrapper for one v4 trial or any v4 command (PRE-REG-stream-complexity-spark-rtm-2026-11-25, "Hardware and clock"):
# refuses inside 06:00-07:30Z, logs the chrony System time offset without gating on it (the prereg's clock rule as
# amended by PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE: the 10 ms reading is a second view and does not gate a
# start; the void test is the 2 s probe, run by v4/run_scored_v4.sh; harness fix 2026-12-07), holds every smx-* container to cpuset 0-6 (re-applied every 5 s, and on demand via
# $SMX_AFTER_UP) and runs the command under taskset -c 0-6. Usage: v4/run_wrapped_v4.sh <command...>
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
CPUSET="0-6"
HM="$(date -u +%H%M)"
if [ "$HM" -ge 0600 ] && [ "$HM" -lt 0730 ]; then echo "REFUSE: $(date -u +%H:%MZ) is inside the 06:00-07:30Z no-start window" >&2; exit 6; fi
OFF="$(chronyc tracking 2>/dev/null | awk '/^System time/ {print $4}')"
echo "chrony System time offset at start: '${OFF:-unreadable}' s ($(chronyc tracking 2>/dev/null | awk -F': ' '/^System time/ {print $2}')); reported, not gated"
cap_all() { for c in $(docker ps -q --filter 'name=smx-'); do
    cur="$(docker inspect -f '{{.HostConfig.CpusetCpus}}' "$c" 2>/dev/null)"
    [ "$cur" = "$CPUSET" ] && continue
    # Stop rule 5 evidence (harness fix 2026-12-07, before the 1x trials): every container found outside the set is
    # logged with a UTC timestamp and its name, so a correction inside a measured window can be shown or ruled out.
    echo "CPUSET-CORRECTION $(date -u +%FT%TZ) $(docker inspect -f '{{.Name}}' "$c" 2>/dev/null) was '${cur:-unset}' -> $CPUSET" >&2
    docker update --cpuset-cpus "$CPUSET" "$c" >/dev/null 2>&1; done; }
export SMX_AFTER_UP="cap_all"; export -f cap_all; export CPUSET
( while :; do cap_all; sleep 5; done ) & EN=$!
trap 'kill $EN 2>/dev/null' EXIT
taskset -c "$CPUSET" "$@"
