#!/usr/bin/env bash
# DuckDB 2.0.1 guard sweep. Serial, taskset -c 0-6. Never touches the 1.5.3 venv or any guard's own results/.
# Each guard runs from a scratch copy under results/work/. See PREREGISTRATION-2026-12-04.md.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
LAB="$(dirname "$HERE")"
OUT="${SWEEP_OUT:-$HERE/results}"; WORK="$OUT/work"; VENVS="$OUT/venvs"
DUCK="${SWEEP_DUCK:-2.0.1}"   # rerun 2026-12-05: SWEEP_OUT, SWEEP_DUCK and SWEEP_ONLY (space-separated guard names) added
mkdir -p "$OUT" "$WORK" "$VENVS"

# Refuse to start inside the cron window 06:00-07:30Z.
hm=$((10#$(date -u +%H%M)))
if [ "$hm" -ge 600 ] && [ "$hm" -lt 730 ]; then echo "refusing: cron window (06:00-07:30Z)"; exit 2; fi

# guard|reproduce command (run inside the copied guard dir)|1.5.3 reference file (relative to the guard dir)
GUARDS=(
"ocsf-pruning-correctness|python run.py|results/results.json"
"parquet-checksum-integrity|python run.py|results/results.json"
"parquet-library-matrix|python run.py|results/results.json"
"parquet-determinism-encryption|python run.py|results/results.json"
"ocsf-nested-type-fidelity|python run.py|results/results.json"
"ocsf-temporal-null-coercion|python run.py|results/results.json"
"ocsf-parquet-determinism|python determinism_probe.py|"
"ocsf-sigma-detection|python run.py|results/results.json"
"ocsf-write-inlining|python run.py|results/results.json"
"ocsf-streaming-cadence|python run.py|results/results.json"
)

printf 'guard\tstatus\twall_s\tduckdb\n' > "$OUT/SUMMARY.tsv"
errs_in_row=0; last_cause=""

for entry in "${GUARDS[@]}"; do
  IFS='|' read -r g cmd ref <<<"$entry"
  gd="$OUT/${g:?}"; mkdir -p "$gd"
  if [ -n "${SWEEP_ONLY:-}" ] && ! [[ " $SWEEP_ONLY " == *" $g "* ]]; then continue; fi
  src="$LAB/${g:?}"
  if [ ! -d "$src" ]; then echo "ERROR(missing dir)" > "$gd/status.txt"; printf '%s\tERROR(missing)\t0\t-\n' "$g" >> "$OUT/SUMMARY.tsv"; continue; fi

  # Fresh venv per guard: the guard's own requirements with duckdb swapped to 2.0.1.
  req="$src/requirements.txt"; [ -f "$req" ] || req="$LAB/requirements.txt"
  sed -E "s/^duckdb==.*/duckdb==$DUCK/; s/^getdaft==/daft==/${SWEEP_SED:+; $SWEEP_SED}" "$req" > "$gd/requirements-2x.txt"
  grep -q "^duckdb==$DUCK" "$gd/requirements-2x.txt" || echo "duckdb==$DUCK" >> "$gd/requirements-2x.txt"
  rm -rf "${VENVS:?}/${g:?}"
  if ! { python3 -m venv "$VENVS/$g" && "$VENVS/$g/bin/pip" install -q -r "$gd/requirements-2x.txt" > "$gd/pip.log" 2>&1; }; then
    echo "ERROR(install)" > "$gd/status.txt"; printf '%s\tERROR(install)\t0\t-\n' "$g" >> "$OUT/SUMMARY.tsv"
    if [ "$last_cause" = install ]; then errs_in_row=$((errs_in_row+1)); else errs_in_row=1; fi; last_cause=install
    [ "$errs_in_row" -ge 2 ] && { echo "stop rule: two install errors in a row"; break; }
    continue
  fi

  # Scratch copy of the guard plus lib/, so the guard's results/ writes land here, not in the 1.5.3 tree.
  rm -rf "${WORK:?}/${g:?}"
  cp -r "$src" "$WORK/$g"; [ -d "$WORK/lib" ] || cp -r "$LAB/lib" "$WORK/lib"
  rm -rf "${WORK:?}/${g:?}/results" "${WORK:?}/${g:?}/__pycache__"; mkdir -p "$WORK/$g/results"
  # Sibling inputs some guards resolve via HERE/../ (sigma: Store F and the ground truth).
  # SWEEP_PATCH: optional sed expression applied to the work copy of run.py (post-hoc ports only; never the guard source).
  [ -n "${SWEEP_PATCH:-}" ] && sed -i -E "$SWEEP_PATCH" "$WORK/$g/run.py"
  if [ "$g" = ocsf-sigma-detection ]; then
    mkdir -p "$WORK/bench-a-context-collapse/_work" "$WORK/ocsf-semantic-testbed/_work"
    [ -d "$WORK/bench-a-context-collapse/_work/store_f" ] || cp -r "$LAB/bench-a-context-collapse/_work/store_f" "$WORK/bench-a-context-collapse/_work/store_f"
    [ -f "$WORK/ocsf-semantic-testbed/_work/ground_truth.json" ] || cp "$LAB/ocsf-semantic-testbed/_work/ground_truth.json" "$WORK/ocsf-semantic-testbed/_work/ground_truth.json"
  fi

  py="$VENVS/$g/bin/python"
  {
    echo "date_utc $(date -u +%FT%TZ)"
    echo "python $($py -c 'import sys;print(sys.version.split()[0])')"
    echo "duckdb $($py -c 'import duckdb;print(duckdb.__version__)')"
    echo "nproc_under_taskset $(taskset -c 0-6 nproc)"
    echo "load_before $(cut -d' ' -f1-3 /proc/loadavg)"
    "$VENVS/$g/bin/pip" freeze
  } > "$gd/versions.txt" 2>&1
  dv=$($py -c 'import duckdb;print(duckdb.__version__)' 2>/dev/null)
  if [ "$dv" != "$DUCK" ]; then echo "ERROR(version $dv)" > "$gd/status.txt"; printf '%s\tERROR(version)\t0\t%s\n' "$g" "$dv" >> "$OUT/SUMMARY.tsv"; continue; fi

  # venv first on PATH so "python" in the reproduce line is the 2.0.1 venv python.
  t0=$(date +%s)
  ( cd "$WORK/$g" && PATH="$VENVS/$g/bin:$PATH" timeout 3600 taskset -c 0-6 bash -c "$cmd" ) > "$gd/run.log" 2>&1
  rc=$?; wall=$(( $(date +%s) - t0 ))
  echo "wall_s $wall exit $rc load_after $(cut -d' ' -f1-3 /proc/loadavg)" > "$gd/wall.txt"

  if [ $rc -ne 0 ]; then
    status="ERROR(exit $rc)"; [ $rc -eq 124 ] && status="ERROR(timeout)"
    if [ "$last_cause" = run ]; then errs_in_row=$((errs_in_row+1)); else errs_in_row=1; fi; last_cause=run
  else
    errs_in_row=0; last_cause=""
    if [ -n "$ref" ] && [ -f "$WORK/$g/results/results.json" ]; then
      cp "$WORK/$g/results/results.json" "$gd/results-$DUCK.json"
      if python3 "$HERE/compare.py" "$src/$ref" "$gd/results-$DUCK.json" > "$gd/compare.txt" 2>&1; then status="PASS"; else status="FLIP"; fi
    else
      status="RAN(compare by hand against the guard RESULTS.md; see run.log)"
    fi
  fi
  echo "$status" > "$gd/status.txt"
  printf '%s\t%s\t%s\t%s\n' "$g" "$status" "$wall" "$dv" >> "$OUT/SUMMARY.tsv"
  [ "$errs_in_row" -ge 2 ] && { echo "stop rule: two run errors in a row"; break; }
done
cat "$OUT/SUMMARY.tsv"
