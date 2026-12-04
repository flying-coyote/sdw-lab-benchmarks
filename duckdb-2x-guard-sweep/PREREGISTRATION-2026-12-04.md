---
type: benchmark-preregistration
title: "duckdb-2x-guard-sweep: DuckDB 2.0.1 currency sweep of the version-bound correctness guards (2026-12-04)"
created: 2026-12-04
status: draft, to be frozen (commit + sha256 recorded) before any run; not owner-reviewed
precedent: duckdb-edge-floor/PREREGISTRATION-2026-11-16-ADDENDUM-QUIET.md
parents: each guard's bench.yaml (all `prereg: none` except ocsf-sigma-detection); BENCHMARK-BACKLOG.md line ~308 (re-run on library/engine upgrade)
---

# DuckDB 2.0.1 currency sweep of the correctness guards

Not blind: I have read the 1.5.3 results files. Public material only; synthetic, seeded data; single host.
Anything not specified here and done after seeing data is labelled post-hoc.

## Primary-source check (2026-12-04)

- PyPI `duckdb` 2.0.1 exists: wheels for cp311 and cp312-abi3 on 7 platforms plus an sdist, all uploaded
  2026-11-20 13:35 UTC, `requires_python >=3.11`.
- GitHub release v2.0.1, published 20 Nov 13:34 UTC. Its notes call it "a bug fix release for various issues
  discovered after we released v2.0.0" and list no breaking changes or deprecations. Entries that touch what the
  guards measure: Parquet writer keeps min/max in RETURN_STATS for all-NULL row groups; new `parquet_can_have_nan`
  setting; casts TIMESTAMPTZ_NS to TIMESTAMP; ANY/ALL comparison against ARRAY(SELECT ...); greedy join ordering;
  a reverted CREATE SECRET refusal.
- The v2.0.0 release page is the major version, and only its PR titles were readable to me (the page was truncated
  at 100000 of 168332 characters and the announcement post was not read). Titles that matter here: "Nested
  Comparison Semantics", "Automatically promote DECIMAL past the BIGINT boundary", "Fix Mark Join Null Handling",
  "Remove icu dependency, instead implement TimeZone and Calendar functionality ourselves", "Convert TIMETZ to UTC on
  parquet write", "Enable DICT_FSST by default", "Don't push down CAST if there's a TRY_CAST". Titles are not
  official breaking-change text; the 2.0.0 post should be read before the freeze.
- The lab pins `duckdb==1.5.3` (`requirements.txt:9` and each bench's requirements).

## Known 2.0.0 changes (read 2026-12-04, before any run; amendment, original text above and below unchanged)

Sources: announcement https://duckdb.org/2026/10/21/announcing-duckdb-200.html ; migration guide
https://duckdb.org/docs/2.0/operations_manual/migration ; release notes https://github.com/duckdb/duckdb/releases/tag/v2.0.0
(PR titles read in full, no Breaking Changes section there; the announcement post says "a small set of breaking changes"). Guard
sources were not grepped for these constructs; "may touch" below is a reading of the notes, not a confirmed hit.

- Untyped NULL: "An untyped NULL now keeps the NULL type instead of defaulting to INTEGER." May touch guards 6 and 5.
- Division: integer division and modulo by zero now raise an error instead of returning NULL (migration guide). Could turn a
  guard into ERROR, or change a NULL-propagation answer.
- Regex: `~` and `!~` now do partial matching, PostgreSQL-style (migration guide); PR "Make regex operators match PostgreSQL
  behaviour". May touch guard 8 (Sigma regex via DuckDB).
- Literals: "X'...' and B'...' literals now produce BLOB and BITSTRING values instead of the VARCHAR strings." May touch 1 to 5.
- New PEG parser default (`SET enable_legacy_parser = true` reverts); single-arrow lambda disabled by default; errors inside an
  explicit transaction abort it.
- ICU removed: "the ICU library is gone entirely"; the announcement says "Everything keeps working exactly as before".
  Unverified by me; guard 6 is the test.
- Storage: "DuckDB versions before 2.0 cannot read database files created by DuckDB 2.0." Matters only for DuckDB-format files.
- Parquet PR titles: TIME_NS read/write, BYTE_STREAM_SPLIT for INT32/INT64, writer ColumnMetaData.encoding_stats, strict
  bloom-filter NaN skip, infinite-timestamp handling, `data_page_size_limit`. Possible byte changes (guards 2, 4, 7).
- NULL/window PR titles: "Fix Mark Join Null Handling", "Fix NULL handling in ASOF join prefix comparisons", "Fix
  RANK/PERCENT_RANK/CUME_DIST peers when...", "Compare window partitions as sets". May touch 1 and 8.
- JSON: "Auto-detect ISO-8601 timestamps with offsets as TIMESTAMPTZ in JSON" (guards using JSON ingest, 5 and 6).

DuckLake (guards 9 and 10): `ducklake` build for 2.0.1 exists. HTTP 200, 17,555,781 bytes at
https://extensions.duckdb.org/v2.0.1/linux_amd64/ducklake.duckdb_extension.gz . Docs https://duckdb.org/docs/2.0/core_extensions/ducklake.html :
"INSTALL ducklake;" then LOAD (autoloads on ATTACH); DuckLake 1.1 spec ships with DuckDB 2.0. Both guards' `run.py` already
run `INSTALL ducklake; LOAD ducklake`. Catalog-format compatibility with the 1.5.3-era DuckLake version was not documented on that
page (it points to ducklake.select compatibility matrix); guards create fresh catalogs, so I expect runnable, but a changed
spec could move file or commit counts. Sweep needs network for INSTALL (not run today).

### Prediction amendments (originals kept; reasons recorded)

- Prediction for 6 (near even odds of a verdict flip): unchanged in odds; added reason, untyped-NULL typing change.
- Prediction for 5 (lower odds): now moderate; reasons are untyped-NULL typing and "Nested Comparison Semantics".
- Prediction for 8 (expected PASS): held, but with a flagged risk from the `~` partial-match change if the guard's SQL uses it.
- Prediction for 9 and 10 (ERROR risk): lowered, the 2.0.1 extension exists. File and commit-count drift from DuckLake 1.1 is the
  remaining risk; 10 stays "expected PASS" with that caveat.
- Any guard hitting integer division by zero is predicted ERROR, not flip.

## Guards in scope (10)

Answer-equality guards that import DuckDB and run offline from their `reproduce:` line, directories under
`~/sdw-lab-benchmarks/`:

1. `ocsf-pruning-correctness`
2. `parquet-checksum-integrity`
3. `parquet-library-matrix`
4. `parquet-determinism-encryption`
5. `ocsf-nested-type-fidelity`
6. `ocsf-temporal-null-coercion`
7. `ocsf-parquet-determinism` (`determinism_probe.py`)
8. `ocsf-sigma-detection` (`run.py`, the DuckDB execution arm)
9. `ocsf-write-inlining` (DuckLake extension; needs the extension build for 2.0.1)
10. `ocsf-streaming-cadence` (DuckLake extension; file and commit counts are the compared answers)

Out of scope, with reason: `ocsf-catalog-contention` and `ocsf-storage-endurance` (timing and multi-week endurance,
no answer-equality question; storage-endurance's Tier-A gate is realized DWPD); `ocsf-nl2sql-silenterror`,
`ocsf-mapping-oracle`, `ocsf-deterministic-mapper`, `ocsf-airgap-agent`, `ocsf-semantic-query` (local or frontier
model legs, not engine-bound); `ocsf-marimo-hunt` (notebook substrate size, not an answer); `sigma-portability`
and `ocsf-mapping-fidelity` (no DuckDB). In guards 1 to 5 DuckDB is one of several engines or writers, so the
sweep changes DuckDB only and every other library stays on its pin.

## Method

- Per guard, a fresh venv (`python3 -m venv`) with that guard's own `requirements.txt` (root `requirements.txt`
  where it has none) with `duckdb==1.5.3` replaced by `duckdb==2.0.1`. Guards with unpinned packages
  (`ocsf-sigma-detection`: pysigma, pysigma-backend-sqlite) record the resolved versions; that is a known confound.
- The guard directory and `lib/` are copied into `results/work/<guard>/` and run there, so the guard's own
  `results/` writes cannot touch the 1.5.3 outputs. The existing 1.5.3 environment and `results/` are never touched.
- Serial, one guard at a time, `taskset -c 0-6` (7 CPUs), DuckDB thread count left to the guards' own settings
  (`lib/common.py` deliberately does not set `threads`), so DuckDB sees at most 7 CPUs. No other heavy job on the
  host. Cron windows 06:00 to 07:30Z, 08:00 to 08:30Z, 09:30Z are avoided; the runner refuses to start inside
  06:00 to 07:30Z.
- Recorded per guard: `python`, `duckdb.__version__`, `pip freeze`, `nproc` under the taskset, host load before
  and after, wall time, exit code, full stdout and stderr.
- Reference: the committed 1.5.3 `results/results.json` of each guard (for guard 7, the logical-hash lines in
  `RESULTS.md`, compared by hand). The 1.5.3 outputs are not re-run.

## Pass and fail (per guard)

- **PASS**: every answer field equals the 1.5.3 record. Answer fields are counts, hashes, per-library
  correct/incorrect verdicts, equality flags and detection or file counts. `compare.py` diffs the two JSONs after
  dropping only these key names (frozen here): `environment`, `elapsed_s`, `wall_s`, `*_ms`, `*_sec`, `timestamp`,
  `created`, `path`, `tmp*`. Anything else that differs is a diff, and a timing field outside that list is reported,
  not silently dropped.
- **FLIP**: at least one answer field differs. A guard whose verdict (a library or engine correct vs wrong, equal vs
  unequal) changes is a **verdict flip**; a guard that differs only in a byte hash of a written file is a **byte
  flip** and is reported separately, since logical-row equality is the claim for guards 2, 4 and 7.
- **ERROR**: the guard does not run on 2.0.1 (import, API, extension unavailable). Recorded as not-runnable, never
  as pass or fail, with the traceback.
- No retries on a flip, per the overnight plan. A second run is allowed only to check that a PASS or ERROR is
  stable, and it is labelled as such.

## Predictions (stated before running)

- Expected PASS on 2.0.1: 1, 3, 8, 10 (1.5.3 passed; no relevant 2.0.x change I could see). I hold this loosely for
  1 and 3 because DuckDB is one reader and one writer among five libraries there, and the release notes touch the
  Parquet writer.
- Expected byte flip, logical PASS: 7 (and the file-byte lines of 2 and 4). DICT_FSST on by default and the
  TIMETZ and writer-stat changes can move written bytes, while the row-set hash should hold. If the logical hash
  moves, that is a verdict flip and the loud result.
- Expected possible verdict flip: 6 (`ocsf-temporal-null-coercion`, run under `TZ=America/New_York`) because
  2.0.0 replaced the icu dependency with its own TimeZone and Calendar code, and naive-timestamp handling is what
  the guard exists to catch. I put it near even odds. Also 5 (`ocsf-nested-type-fidelity`) because of "Nested
  Comparison Semantics" and the ANY/ALL entry, at lower odds.
- Expected ERROR risk: 9 and 10, if the `ducklake` extension for 2.0.1 is missing or its catalog format moved,
  and 4 if the `chdb` or `datafusion` pins do not install beside 2.0.1. The extension repository returned HTTP 200
  for `vortex` on 2.0.1 per the overnight plan; I have not checked `ducklake`.
- Expected overall: 7 of 10 PASS (a point guess with no basis beyond the above), at most 2 verdict flips.

## Stop rules

- A guard FLIPs on a verdict: keep its logs, continue to the next guard (they are independent), and report the flip
  first; no retry.
- Two ERRORs in a row from the same cause (install, network, extension host): stop the sweep and report.
- A guard over 60 minutes wall: kill it, tag ERROR (timeout). Whole sweep over 3 hours: stop.
- Free disk under 10 GB or swap rising: stop. (Manual check; the runner does not enforce it.)

## What a flip would change (file names only)

- Verdict flip in 6: `ocsf-temporal-null-coercion/README.md` and its `results/RESULTS.md`; essay and book text
  citing the naive-timestamp finding (names to be filled from a grep before the run, not guessed here).
- Verdict flip in 1, 3 or 5: `ocsf-pruning-correctness/README.md`, `parquet-library-matrix/README.md`,
  `ocsf-nested-type-fidelity/README.md`, the `H-ENGINE-ANSWER-EQUIVALENCE-01` hypothesis file in
  `~/project1/01-knowledge-base/hypotheses/`, and `BENCHMARK-BACKLOG.md` line ~308.
- Byte flip only in 2, 4, 7: `ocsf-parquet-determinism/RESULTS.md` and the "reproducible file" wording in
  `parquet-checksum-integrity/README.md`; no hypothesis moves.
- Any flip: the claim becomes version-bound and the page says which version (overnight plan, job 3), and
  `VERSION-CURRENCY-2026-06-14.md` gets a dated line. Hypothesis confidence moves go through the evidence gate and
  Jeremy; nothing here moves one.

## Outputs

`results/<guard>/{run.log,versions.txt,wall.txt,status.txt,results-2.0.1.json,compare.txt}`, `results/SUMMARY.tsv`
(guard, status, wall seconds, duckdb version), then `RESULTS-2026-12-04.md`. Evidence tier: lab measurement, single
host, synthetic data.
