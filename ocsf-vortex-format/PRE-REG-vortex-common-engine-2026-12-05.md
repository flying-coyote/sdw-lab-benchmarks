---
type: benchmark-spec
title: "PRE-REG: Vortex vs Parquet read by one engine (DuckDB), removing the first pass's engine confound"
status: frozen
created: 2026-12-05
frozen-at: 2026-12-05 (commit below; harness hash added before the first timed trial)
frozen-by: Work hub main session (agent draft, rulings in "Freeze rulings"; not owner-reviewed, $0 local bench)
evidence-tier: B
depends_on:
  - "LOAD-TEST-2026-12-05.md"
  - "README.md (first pass, verdict CAVEAT)"
  - "../BENCHMARKING-METHODOLOGY.md (sections 4, 5, 7a, 9, 12)"
tags: [vortex, parquet, duckdb, pre-registration, draft]
---

# PRE-REG: Vortex against Parquet, one engine

**Status: DRAFT 2026-12-05. Not frozen.** Nothing here is scored, and no timing has been run. Per methodology section 12 the freeze happens by a commit of this file plus its `.sha256` before the first scored run, with an owner ruling or a plain statement that an agent froze it unreviewed. Edits before the freeze are free; after it, changes go in a dated amendment below the hashed body.

## Question

When one engine reads both formats, DuckDB over Parquet (zstd) against DuckDB over Vortex, on the same OCSF-shaped data, how do size on disk, write time, full-scan latency and a low-selectivity needle query compare, and does the first pass's Vortex read advantage survive once the reader is no longer a variable?

The first pass (`README.md`, `results/results.json`, 2026-06, verdict CAVEAT) read Parquet with pyarrow and Vortex with `vortex-data` 0.74.0, so any latency gap mixed format and reader. It found Vortex 14.9 MB against Parquet 11.8 MB (P/V 0.79, Vortex larger), full decode 24.5 ms against 40.4 ms and needle 10.8 ms against 36.9 ms (medians of 5, CV 3 to 17%). The load test (`LOAD-TEST-2026-12-05.md`) shows the vortex extension loads, writes and reads on DuckDB 1.5.3 and 2.0.1, so the comparison is now possible.

## Hypothesis (predicted direction)

H1. Under DuckDB 2.0.1 at 1,000,000 rows, Vortex's needle latency is lower than Parquet's, and its full-scan latency is within the noise band of Parquet's, because the first pass's scan advantage came mainly from the reader and not the format.

Frozen predictions (to be fixed at the freeze; bands are my guesses and I hold them loosely):

- P1 needle: Parquet median / Vortex median in 1.3 to 3.0.
- P2 full scan: Parquet median / Vortex median in 0.8 to 1.25.
- P3 size: Vortex bytes larger than zstd-Parquet bytes at 1,000,000 rows (P/V below 1.0, as in the first pass), though the 20,000-row smoke had Vortex smaller, so this is the least certain call.
- P4 write: DuckDB `COPY` to Vortex slower than to Parquet.
- P5 equality: row count, needle count, group-by result and the logical fingerprint identical across formats on every trial.
- P6 version: the 1.5.3 and 2.0.1 ratios for P1 and P2 land in the same bands (the extension builds differ, 544b563 against 89091fc7df at load-test time).

## What would prove it wrong

- **FALSIFIED (needle):** P/V below 1.0, or any gap smaller than the larger of the two arms' CVs, on 2.0.1 at 1,000,000 rows. Then the first pass's needle gap was reader-side and Vortex has no needle edge under DuckDB.
- **FALSIFIED (scan-confound explanation):** full-scan P/V above 1.5 with the gap exceeding both CVs. Then the format itself carries a scan advantage the common engine keeps, and H1's "reader, not format" reading is wrong.
- **FALSIFIED (the opposite direction):** full-scan P/V below 0.67, meaning Parquet is clearly faster under DuckDB.
- **INDETERMINATE:** anything else, including either arm's CV above 10% after the allowed re-runs. Numbers are reported as measured and no rule is written.
- **Void on answers:** any answer inequality (P5) removes timings for that format and scale and becomes the finding.
- No hypothesis confidence changes under any outcome; this feeds the `/writing/lakehouse/v4-vs-ducklake` wording only, and only after the publish gate.

## Corpus

Reuse the first pass's data source exactly: `build_table()` in `run.py`, an OCSF Network Activity table of seeded numpy rows (`common.MASTER_SEED + 7`), columns `time` (int64 ms, sorted with jitter), `class_uid` (int32 constant 4001), `activity_id` (int32, 1 to 6), `src_ip` (high-cardinality string), `dst_port` (int32, weighted, 3389 a 5-in-100 minority), `bytes_out` (int64). Needle `dst_port = 3389`; truth is computed from the table, which gave 55,758 at 1,000,000 rows. Scales: 1,000,000 (first-pass parity, primary) and 10,000,000 (a scale check, same seed, same generator, reported separately). `run.py` is not edited; the new harness imports `build_table` or copies it verbatim, and records the table's logical fingerprint (`common.logical_fingerprint`) in the results.

Both files are produced by DuckDB from the same in-memory table: `COPY t TO ... (FORMAT parquet, COMPRESSION zstd)` and `COPY t TO ... (FORMAT vortex)`. Secondary, size-only arm: the first pass's `vortex-data` 0.74.0 file (`_work/ocsf.vortex`, 14,916,824 bytes) and Parquet file (11,847,345 bytes), to show whether the writer or the format sets the size gap. Row-group size and Parquet codec level are DuckDB defaults, recorded from the footer.

## Metrics

1. **Size on disk:** bytes of each file, plus the Parquet footer codec and row-group count and the Vortex layout summary if the extension exposes one.
2. **Write time:** wall time of the `COPY` statement, from an in-memory table, one file per format, separate from read latency; median of the trials below.
3. **Full-scan latency:** `SELECT count(*), sum(bytes_out), max(src_ip) FROM <src>`, which touches every column kind and cannot be answered from metadata.
4. **Needle latency:** `SELECT count(*), sum(bytes_out) FROM <src> WHERE dst_port = 3389`.
5. **Answer equality:** row count, needle count and sum, a `GROUP BY dst_port` result, and the logical fingerprint of `SELECT *`, each compared across formats and against numpy truth.

Latency is hot only (OS cache warm after one warmup); cold needs a privileged drop-caches this box doesn't give, so the runs are labelled hot/warm and no cold claim is made. Timing is DuckDB's own wall time around `fetchall()` via `time.perf_counter`, not the profiler.

## Trials and CV gating (methodology section 4)

- 1 warmup plus 7 timed trials per query per format per DuckDB version per scale, interleaved by format (P, V, P, V) so drift hits both arms alike. Median and CV reported for every latency.
- A difference is called real only if it exceeds the larger of the two arms' CVs. A ratio is not quoted as "N times faster" where either CV is at or above N percent of the gap.
- CV above 5% on an arm triggers one batch re-run of that arm; above 10% after the re-run the arm is INDETERMINATE for that query. (The first pass had CV up to 16.7% on 5 trials, which is why the threshold is explicit.)
- Write time: 5 trials, a fresh output file each, median and CV.
- Both DuckDB versions run separately; 2.0.1 is primary, 1.5.3 is the first pass's pin and the replication.

## Stop rules

- **Answer inequality:** any P5 failure stops that format's timings and is reported as the result.
- **Extension failure:** `INSTALL`/`LOAD vortex` error, a hash different from the one recorded at the pre-run check, or any crash mid-trial stops the run; no partial timings are quoted.
- **Resource:** one heavy job at a time (methodology section 5), all processes under `taskset -c 0-6`, DuckDB `SET threads = 7`. Stop if resident memory passes 24 GB or the box stalls (the 2026-11-25 hang happened at 12 threads).
- **Re-run cap:** a trial may be re-run at most twice after being voided; a third void stops the bench and reports the cause.
- **Clock rule (below).**
- **No peeking edits:** the queries, bands and decision rules above don't change after the first scored run; anything else is a dated amendment.

### Clock rule

The box clock was seen jumping 1.15 s against NTP on 2026-12-05 with two `chronyd` processes running. So, before and after every timed trial:

1. Run `chronyc tracking` and record the full output with a UTC timestamp in `clock-<trial>.txt`.
2. Parse `System time`. A trial is **void** if the absolute offset is 10 ms or more at either check, or if `chronyc` fails, or if `pgrep -c chronyd` differs from the count recorded at run start (a restart or a second daemon appearing). Voided trials are kept in the log, marked void, and re-run under the re-run cap.
3. Report the void count per arm. If more than a quarter of all trials are void, the run stops and the clock is fixed first.

Second view, reported beside the first and not replacing it: a 2-second wall-clock probe across the trial, as in `stream-complexity/PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE.md`. That addendum found the 10 ms offset flag fires on roughly half of samples without any step when PHC0 and the NTP server disagree by about 0.785 s, and that durations are unaffected by a constant offset. This bench keeps the 10 ms rule as asked because its trials are tens of milliseconds long and a step during one would corrupt a duration, but a trial that is clean under the step test and void under the 10 ms rule is reported as such, not hidden. Which clock is right in absolute terms is not settled here.

## Pins

- Python 3.12.3, run with `-I`; pyarrow 26.0.1 and numpy 2.5.5 (the load-test versions); DuckDB 2.0.1 and 1.5.3 exact.
- The vortex extension build hash recorded at the pre-run check and re-checked before each version's run (load-test hashes: 1.5.3 `544b563`, 2.0.1 `89091fc7df`, repository `core`). The first pass's `vortex-data` 0.74.0 is needed only for the secondary size arm.
- A `requirements-common-engine.txt` and a `.sha256` file listing the hashes of this pre-registration, the harness, the requirements file and the generated corpus's logical fingerprint (methodology sections 9 and 12). The existing `requirements.txt` is left unchanged because it pins the first pass.
- Rig stamp (section 7b) at the top of RESULTS: date, DuckDB and extension versions, Windows power plan (High Performance, confirm with `env_characterize.py`), chrony state, and the CPU pin.

## Output directory

`~/sdw-lab-benchmarks/ocsf-vortex-format/results-common-engine-2026-12-05/` for `results.json`, per-trial `clock-*.txt`, the `.sha256`, and `RESULTS-common-engine-2026-12-05.md`; work files under `_work/common-engine/`. The first pass's `results/results.json` is not overwritten.

## Threats to validity

- Single host (Ryzen 7 5800H, WSL2), synthetic seeded data with more entropy than some real telemetry, one query shape per metric, hot cache only.
- The extension is young and its version is a build hash, so a rebuild under the same DuckDB version could move the numbers; the hash check bounds this and does not remove it.
- DuckDB's Vortex writer and the `vortex-data` writer may choose different encodings, so the primary size result belongs to DuckDB's writer; the secondary arm shows the other.
- Vortex is not yet an Iceberg data file format, so none of this is a swap-in result for the lakehouse stack. Tier B, an agent drafted it, and the owner's review is part of the freeze.


## Freeze rulings (Work hub master session, 2026-12-05, before any timed trial)

- **Scale.** 1,000,000 rows only. The 10,000,000-row scale and the secondary size arm are dropped from this run and stay as a possible later addendum.
- **Bands.** P1 to P6 are frozen as drafted. P3 was written after the 20,000-row smoke had been seen, so it is recorded as the least informative prediction and is not counted as a hit or a miss in the headline.
- **Void rule.** The step test from `stream-complexity/PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE.md` is the primary void rule, because Addendum 2 shows the 10 ms offset flag fires on about half of samples with no step, which would trip the quarter-void stop for reasons that don't affect durations. A trial is void if the 2-second wall-clock probe shows a step of 10 ms or more during the trial, or if the chronyd count changes. The `chronyc` offset is still recorded before and after every trial as the second view and is reported beside the result.
- **Harness.** It is written after this freeze. Its hash goes into the `.sha256` file before the first timed trial, and any change after that is a dated addendum.

## Open for the owner before freeze (resolved above)

- Are the 10,000,000-row scale and the secondary size arm worth the session time, or does 1,000,000 alone suffice?
- Are the prediction bands right, particularly P3 (size), where the smoke test pointed the other way from the first pass?
- Keep the 10 ms void rule as written, or switch to the step-test rule from Addendum 2?

## Paste-ready ledger bullet (for `PRE-REGISTRATION-LEDGER.md`; not applied, file not found in the lab folder)

```markdown
- **Vortex vs Parquet under one engine (DuckDB 1.5.3 and 2.0.1)** (DRAFT 2026-12-05;
  `~/sdw-lab-benchmarks/ocsf-vortex-format/PRE-REG-vortex-common-engine-2026-12-05.md`). Removes the first pass's reader confound.
  Predicts needle P/V 1.3 to 3.0 and full scan within 0.8 to 1.25. Falsifiers: needle P/V < 1.0, or scan P/V > 1.5.
```
