---
type: benchmark-result
title: "RESULTS: Vortex vs Parquet read by one engine (DuckDB), 1,000,000 rows"
status: scored
created: 2026-12-05
evidence-tier: B
depends_on: ["../PRE-REG-vortex-common-engine-2026-12-05.md (frozen at lab commit 0b14a00, incl. Freeze rulings)"]
---

# Results: Vortex against Parquet under one engine

Scored exactly against the frozen P1 to P6 and falsifiers. Raw data: `results-2.0.1.json`, `results-1.5.3.json` (every attempt row), `trials-*.jsonl`, `clockprobe-*.tsv`, `clock-*.txt`, `scorecard.json`. Hashes: `common-engine.sha256` (written 02:55 local before the first timed trial; harness, probe helper, scorer, requirements, pre-registration, corpus fingerprint). Scoring interpretations (ratio = Parquet median / Vortex median; gap = relative gap of slower over faster arm; P6 = both versions in band for both queries) are fixed in `score_common_engine.py` before the run.

## Rig stamp

- 2026-12-05, WSL2, Ryzen 7 5800H, `taskset -c 0-6`, DuckDB `SET threads=7`, load 1.2 at start, peak RSS 0.87 GB (2.0.1) and 0.91 GB (1.5.3).
- Python 3.12.3 (new venvs `_work/run-3.12/venv-<v>`, per owner ruling), pyarrow 26.0.1, numpy 2.5.5, run with `-I -B`.
- DuckDB 2.0.1 with vortex extension 89091fc7df (core); DuckDB 1.5.3 with 544b563 (core). Both matched the load-test hashes and the pre-run check.
- Corpus: `build_table()` copied verbatim, 1,000,000 rows, logical fingerprint 4fa5fe0f6b3a40b483a8584f5f9a3169 (identical under both versions); needle 55,758, sum(bytes_out) 2,500,934,248,063 as expected.
- Chrony: 2 `chronyd` processes at start and at every check; `chronyc` reported 0.74 s slow of NTP (the PHC0/NTP disagreement documented 12-04). Windows power plan: not confirmed from WSL (`env_characterize.py` not run, to keep this the only heavy job).
- Parquet written by DuckDB: zstd, 9 row groups, footer `DuckDB version v2.0.1 (build 8d78114e90)` / `v1.5.3 (build 14eca11bd9)`.

## Verdicts

| Prediction | Verdict | Evidence (2.0.1 primary) |
|---|---|---|
| P1 needle P/V in 1.3 to 3.0 | MISS (and INDETERMINATE under the CV rule) | 1.12 (P 6.62 ms CV 12.5% after re-run, V 5.90 ms CV 3.7%); gap 12% is below the larger CV |
| P2 scan P/V in 0.8 to 1.25 | MISS | 1.53 (P 16.43 ms CV 3.4%, V 10.72 ms CV 6.0%) |
| P3 size | Reported, excluded from headline | Vortex 14,449,992 B vs Parquet 11,283,111 B, P/V 0.78 (1.5.3: 0.75). Vortex larger, as in the first pass |
| P4 write Vortex slower | HIT | 157.6 ms vs 88.5 ms (V/P 1.78x, CV 3.7% and 3.8%); 1.5.3: 157.1 vs 83.7 ms |
| P5 equality | HIT | count, needle, group-by and fingerprint equal across formats and to truth, before and after timing on both versions; every timed query answer equal to truth |
| P6 versions same bands | MISS | 1.5.3 needle 1.62 is in band, 2.0.1 needle 1.12 is not; 1.5.3 scan 1.87 and 2.0.1 scan 1.53 are both out of band |

Falsifiers on 2.0.1 at 1,000,000 rows:

- **Needle:** INDETERMINATE, because the Parquet arm's CV is 12.5% after the allowed re-run. Reported as measured, no rule written. (On 1.5.3 the needle is not falsified: ratio 1.62, gap 62%, CVs 8.5% and 8.4%.)
- **Scan-confound explanation:** FALSIFIED. Scan P/V 1.53 is above 1.5 and the gap (53%) exceeds both CVs. On 1.5.3 it is also FALSIFIED (1.87). So the format keeps a full-scan advantage under a common engine, and the "reader, not format" reading of the first pass's scan gap is wrong for this query shape. The 2.0.1 ratio sits only 0.03 above the 1.5 line, so that version's falsification is thin; 1.5.3 is not.
- **Opposite direction (scan P/V below 0.67):** not falsified on either version.

No hypothesis confidence changes follow.

## Medians and CVs (ms, final batch, 7 trials; write 5)

| Version | Query | Parquet median (CV) | Vortex median (CV) | P/V | Re-run |
|---|---|---|---|---|---|
| 2.0.1 | needle | 6.618 (12.5%) | 5.899 (3.7%) | 1.12 | both arms (CV was 7.4% and 16.4%) |
| 2.0.1 | scan | 16.429 (3.4%) | 10.715 (6.0%) | 1.53 | both arms (12.1% and 9.8%) |
| 2.0.1 | write | 88.531 (3.8%) | 157.621 (3.7%) | 0.56 | none |
| 1.5.3 | needle | 5.204 (8.5%) | 3.221 (8.4%) | 1.62 | both arms (9.0% and 8.5%) |
| 1.5.3 | scan | 14.451 (7.1%) | 7.745 (4.7%) | 1.87 | both arms (5.5% and 14.1%) |
| 1.5.3 | write | 83.684 (3.1%) | 157.055 (8.5%) | 0.53 | Vortex arm (CV 9.1%) |

A re-run batch replaces the first batch as the arm's final figures; first batches are all kept in the JSON. Arms still above 5% after their one re-run (2.0.1 needle P 12.5%, 2.0.1 scan V 6.0%, 1.5.3 needle 8.5/8.4%, 1.5.3 scan P 7.1%, 1.5.3 write V 8.5%) are reported as measured; only 2.0.1 needle P exceeds the 10% INDETERMINATE line.

## Voids

- Void trials: 0 of 66 attempts on 2.0.1 and 0 of 71 on 1.5.3. By arm (P, V): 0 of 33, 0 of 33 (2.0.1); 0 of 33, 0 of 38 (1.5.3). The quarter-void stop never came near firing.
- Step test (wall delta minus monotonic delta, 10 ms threshold): largest step seen across all trials 1.10 ms. No probe gap over 10 s. Literal Addendum-2 view (wall delta against 2000 ms, 50 ms): 0 flags.
- `chronyd` count was 2 at every check.
- Second view (`chronyc` offset 10 ms or more, or `chronyc` failure, either side of a trial): 53 of 66 (2.0.1) and 59 of 71 (1.5.3) trials were clean under the step test and flagged under the 10 ms offset rule, which is the PHC0/NTP disagreement from the 12-04 finding and not a clock step. Under the original 10 ms offset rule the run would have been void well past the quarter limit.

## Threats

- **Python discrepancy.** The load-test venvs (`_work/loadtest/venv-*`) are CPython 3.14.0, although `LOAD-TEST-2026-12-05.md` says 3.12.3 and the pre-registration pins 3.12.3. The run used new 3.12.3 venvs (owner ruling). The load test's own 3.14.0 environment was therefore not the one scored, and the extension hashes were re-confirmed in the new venvs.
- **Logging defect.** Rows and `clock-*.txt` names carry arm (P or V), phase and slot but no query name, so the files for needle, scan and write collide. In the `clock-*.txt` set, later queries overwrote earlier ones, so the raw `chronyc` text for most needle and scan trials is lost (what survives is the write phase plus the last scan slots). Every row in `results-*.json` and `trials-*.jsonl` still holds the probe verdict, chronyd counts, `chronyc` offsets before and after, and timestamps, and rows appear in run order (needle, scan, write), so nothing needed for scoring is missing. The harness was not changed after the hash; I flag this rather than re-run.
- Single host, WSL2, synthetic seeded data, hot cache only, one query shape per metric; sub-10 ms needle latencies are noisy (2.0.1 needle P CV 12.5%).
- The two versions ran one after the other, not interleaved, and a CV re-run covers one arm alone, so drift between arms is not cancelled in re-run batches.
- Probe construction differs from the 12-04 probe (wall minus monotonic, so sleep jitter cannot look like a step); the probe samples every 2 s, so a step shorter than that is bracketed and not located inside a 6 to 160 ms trial.
- Extension builds are hashes, not releases, and the `core` repository may ship a new build under the same version. The P5 fingerprint was checked before and after timing per format, not inside every trial (every trial's timed answer was compared to truth).
- Windows power plan unconfirmed. Scoring interpretations (gap definition, P6 definition) were mine, fixed before the run. DuckDB's Vortex writer sets the size result; the secondary `vortex-data` size arm was dropped by the freeze ruling. Vortex is not yet an Iceberg data file format, so none of this is a swap-in result.
- Reading, labelled as speculation (tier D): the Parquet row groups here are 9 for 1,000,000 rows, so the scan gap may reflect a per-row-group cost on this layout and not only the format; not tested.

## Bottom line

Under one engine the first pass's scan advantage survives (P/V 1.53 on 2.0.1, 1.87 on 1.5.3, gap beyond both CVs), so the "reader, not format" explanation is falsified on this query. The needle edge is small on 2.0.1 (1.12, indeterminate under the CV rule) though present on 1.5.3 (1.62). Vortex is also larger and slower to write under DuckDB's writer.
