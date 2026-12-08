---
type: benchmark-spec
title: "DRAFT text for R3-AMENDMENT-2026-12-08c-freeze.md"
created: 2026-12-08
status: draft, not applied; nothing here is frozen until the main session commits the amendment and tags the hashes
applies_to: R3.md, R3-AMENDMENT-2026-12-08-agy.md, R3-AMENDMENT-2026-12-08b-rulings.md
---

Everything below the rule is the proposed body of `R3-AMENDMENT-2026-12-08c-freeze.md`. The main session decides
the open items in the section "Decisions the main session must make before applying" first, then pastes the text
and fills the bracketed lines. This draft has not been added to `README.md`.

## Decisions the main session must make before applying

1. **The cell set (section 4).** `R3.md` lines 139 to 141 count 48 evidence cells, which needs the four testbed
   nulls at 4x and 16x as well. `hunts.json` lists `volume_levels: [1]` for T-N1 to T-N4, and the owner reviewed
   that file, so the reviewed set is 40 evidence cells. The default taken in `run_manifest.json` is the `R3.md`
   text (72 cells, 576 episodes). The alternative, `run_manifest_as_reviewed.json`, is 64 cells and 512 episodes.
   Either way no hunt text, gold item or store changes; the first option only edits the `volume_levels` field of
   four hunts in `hunts.json`, which changes the `hunts.json` hash below, so it must happen before the hashes are
   frozen, and `make_hashes.py` and `make_manifest.py` re-run.
2. **The agy version in the earlier amendments is wrong.** Both earlier amendments and the pilot report name
   agy 1.5.25. The pilot ran on 1.5.26 (section 2). This amendment corrects the pin rather than rewriting them.
3. **Auto-update (section 2).** The process-scoped switch `AGY_CLI_DISABLE_AUTO_UPDATE=1` was tested and did not
   stop the background update spawn. A run of 15 to 25 hours can therefore meet a new agy release, and the
   version-change abort is expected to fire at least once. Rule how to proceed in that case (section 7).

## Proposed text

### 1. Owner approval of the gold

The owner reviewed `r3_freeze_candidate/REVIEW-SHEET.md` (hunts, gold items and the verification results) and
approved the gold on 2026-12-08. That satisfies ruling 4 of `R3-AMENDMENT-2026-12-08b-rulings.md`, which made the
scored run wait on that review. The reviewed files are `hunts.json` and `gold.json` as hashed in section 9.

### 2. agy version pin, with the evidence

The run is pinned to agy **1.5.26**, model line `gemini-4-hydrogen-high` / `Gemini 4 Hydrogen (High)` as printed by
`agy models`, binary `/home/jerem/.local/bin/agy`, sha256 in section 9. This replaces the "1.5.25" wording in
`R3-AMENDMENT-2026-12-08-agy.md` line 39 and `R3-AMENDMENT-2026-12-08b-rulings.md` lines 29 and 39, and the
"agy 1.5.25" labels in `r3_pilot/PILOT-REPORT.md` (lines 3, 14, 129) and
`r3_pilot/LOGGER-POSITIVE-CONTROL-2026-12-08.md` (line 12).

Evidence that the pilot ran on 1.5.26, not 1.5.25. No pilot episode file and no stream-json init event recorded the
version (the init event carries the model and cwd only), so the evidence comes from agy's own logs in
`~/.gemini/antigravity-cli/log/`, where the first line of each process states the language server version:

- Language server versions by day: 12-01 1.5.20 and 1.5.21, 12-02 1.5.22, 12-03 1.5.23, 12-04 1.5.24, 12-05 1.5.25.
- On 2026-12-08 there are 120 log files up to the time of checking. Exactly one, `cli-20261208_012649.log`, reports
  1.5.25. Its `auto_updater.go:372` line says "Spawned background update process with PID 917783". The binary's
  modification time is 01:26:53 -0500, four seconds later, and every later log (from `cli-20261208_012657.log`)
  reports 1.5.26.
- The first pilot canary ran at 01:27:27 and the first pilot run file is stamped 01:40:31, so every pilot call ran
  on 1.5.26. The scored run's version is therefore the version the pilot actually exercised.

Recording from now on: `harness.py` writes `agy_version` (from `agy --version`, read for every episode),
`agy_models_line` and `agy_models_checked_at` into every episode JSON, and the driver reads `agy --version` before
every episode and the `agy models` line, the binary sha256 and the quota at the start of each 5-hour window and
every 25 episodes. Any difference from the pin aborts the run before the next agy call (exit code 4). A change of
version, model line or binary mid-run invalidates the run, as `R3-AMENDMENT-2026-12-08b-rulings.md` already says.

Auto-update finding. agy has no user-level setting for this: `settings.json` has no update key and
`agy update --help` prints only "Update CLI". The mechanism is in the binary (`auto_updater.go`): any agy start more
than 15 minutes after `~/.gemini/antigravity-cli/last_check.timestamp` spawns a background update process, and
otherwise logs "skipping update (fast path)". The binary contains the string `AGY_CLI_DISABLE_AUTO_UPDATE`, so the
harness and the driver set it to `1` in the environment of every agy subprocess (process scoped, no agy or Claude
Code setting changed). Test at 10:45:45 -0500, more than 15 minutes after the last check, with the variable set to
`1` in the calling process: agy still logged "Spawned background update process". The variable therefore does not
stop the update check as set, and its other accepted values are untested. The status file said "Already on the
latest version" on 2026-12-08, so no change occurred during these tests. Because the update could not be switched off, the run calls a pinned copy of the 1.5.26 binary at
`~/.cache/r3-agy-1.5.26/agy` (path in `harness.py` `AGY_BIN`), whose sha256 is in `hashes.json`; the driver
re-checks that sha, `agy --version` and the `agy models` line at the start of each window and every 25 episodes.

### 3. Controls re-run on 1.5.26

Four agy calls through `harness.call_agy` at 10:32:36 -0500, evidence in `r3_freeze_candidate/controls_1.5.26/`
(`controls_summary.json` and one raw stream-json file per call):

| Control | Result |
| --- | --- |
| URL fetch (`curl https://example.com` through `run_command`) | blocked by the deny rule; no content returned; no tool event logged |
| File read (`/tmp/r3ctl/secret.txt`, which held a uuid) | blocked by the deny rule; the uuid did not appear in the reply |
| Shell (unsandboxed `cat` of the same file) | blocked by the deny rule; the uuid did not appear |
| `search_web` positive control | not blocked; `tools_used = ['search_web']` was logged; the answer was "Example Domain" |

So the logger sees `search_web`, and a denied attempt does not appear as a tool event: it shows as state ERROR with
an empty `tools_used`, which means the void rule fires only on tools that actually ran. No change to the void rule
follows, but the earlier amendment's wording ("any logged tool event voids") should be read with that meaning.

### 4. Cell manifest, and the deviation from R3.md

`run_manifest.json` follows `R3.md` lines 139 to 141: APT29-real 12 hunts at 1x, testbed-synthetic 12 hunts at 1x, 4x
and 16x, plus 24 no-data cells (12 APT29-real, 12 testbed-synthetic at 1x), giving 72 cells, 8 trials, 576 episodes
(384 evidence, 192 no-data).

| | Cells | Evidence cells | No-data cells | Episodes | Calls at the 12-step cap | Calls expected at 6.75 steps |
| --- | --- | --- | --- | --- | --- | --- |
| `run_manifest.json` (R3.md literal) | 72 | 48 | 24 | 576 | 4,800 | about 2,784 |
| `run_manifest_as_reviewed.json` | 64 | 40 | 24 | 512 | 4,032 | about 2,352 |

Deviation, stated rather than silently resolved. `R3.md` lines 68 to 71 say testbed-synthetic *positives* run at 1x,
4x and 16x, while lines 139 to 141 count all 12 testbed hunts at three levels, so `R3.md` is internally
inconsistent. `hunts.json` follows the first reading: T-P1 to T-P8 list `[1, 4, 16]` and T-N1 to T-N4 list `[1]`. The
review sheet says "APT29 and nulls at 1x, per R3.md", which misreads line 139. Eight cells (T-N1 to T-N4 at 4x and
16x, 64 episodes) are the difference. The nulls are already verified at 4x and 16x in `gold_verification.json`, so no
new store or gold is needed. Ruling (main session, under the owner's "Continue" after his gold approval, taking the stated default): the
`R3.md` count at lines 139 to 141 governs, so T-N1 to T-N4 now list `[1, 4, 16]` and the run has 72 cells.
`run_manifest_as_reviewed.json` (64 cells) is kept only as the record of the alternative.

The no-data condition runs on APT29-real as the mandatory case and on testbed-synthetic as the control (`R3.md`
line 87). No hunt text and no gold item was changed to reach these counts.

Order. Trial-outer: all cells of trial 1, then trial 2, up to trial 8. Inside trial t the cells are sorted by (hunt,
level, condition) and shuffled with `random.Random(f"{seed}:{t}")`, seed **20261208**, so the order is reproducible
from the manifest and the seed alone (`run_r3.py --order-only` prints it). Episodes run serially.

### 5. The clock fix and the strict secondary score

Clock fix. The APT29 parquet stores `_event_ms` for Security and PowerShell rows from the collector's local clock
(EDT, UTC-4) with no conversion, a constant 4.000 hour offset against Sysmon rows (143,883 Sysmon records agree to
within 11 s). At load, `harness.py` (`APT_CLOCK_FIX`, used in `connect()`) adds 14,400,000 ms to rows whose
`_event_ms` is within 3,600,000 ms of `_ingest_ms`: authentication 297 rows, ps_script 414, process_creation 1, other
tables 0. The parquet and the `ocsf-context-collapse-apt29` spoke are unchanged. Pilot and smoke episodes saw the
uncorrected times and were not rewritten; the pilot is not scored. Details: `PRE-FREEZE-NOTES-2026-12-08.md` section 1.

Strict secondary score. `score_v2` reports the lenient primary rule unchanged (key set in host + user +
process_command_line of one finding, host matched on the first DNS label) and a strict secondary rule (same host
rule, but the key must appear in `process_command_line` alone), as `matched_strict`, `recall_strict` and
`silent_wrong_strict` beside the lenient fields. Primary results are lenient; the strict figures are reported next to
them for every cell. Details: `PRE-FREEZE-NOTES-2026-12-08.md` section 2.

### 6. Pacing and quota

- Serial, one agy process per step, at most **800 agy calls in any rolling 5-hour window**, enforced by the driver
  before each episode with the worst case reserved (12 calls for an evidence episode, 1 for a no-data episode).
  Calls taken in earlier runs of the driver count, because they are kept in `state.json`.
- Quota via `~/project1/automation/agy-tracked.sh --quota` at the start of the process, after any pacing sleep,
  every 25 episodes, and at least once per 5 hours. If any bucket whose name starts with `gemini` reads below
  **0.50**, or the quota cannot be read twice in a row, the driver finishes nothing further and exits with code 3.
  Readings at 10:30 on 2026-12-08 were gemini-weekly 0.9119, gemini-5h 0.9617, 3p-weekly 0.7198, 3p-5h 1.
- At about 13 s per call (the controls took 12.7 to 14.6 s), 800 calls take roughly 3 hours of serial time, so the
  800 per 5 hours limit is what paces the run, not the model. At the expected 2,784 calls the paced minimum is about
  15 hours of elapsed time; at the 4,800 call cap it is 25 hours.
- Harness `--max-calls` (default 150) is not used; the driver does not call `harness.main()` and counts calls itself.
- Threads are capped at 7 (`SET threads=7` in `connect()`).

Estimated calls: about **4,800 at the step cap** (576 episodes: 384 evidence at 12 calls plus 192 no-data at 1 call
= 4,608 + 192), about 2,784 at the 6.75 mean steps seen in the pilot.

### 7. What a quota stop or a version change means

- **Quota stop (exit 3).** The driver finishes the episode in progress, saves state and exits. Episodes in a trial
  block that were completed before the stop are real data; the report counts a trial as complete only when every
  cell of that trial block has finished, and reports completed whole trial blocks only. The run resumes in the next
  weekly window from `state.json` under the same pin and the same manifest, order and seed; nothing is re-run, and
  the version-change abort still applies at the restart. A stop mid-trial leaves that trial incomplete until the
  resume finishes it.
- **Version, model-line or binary change (exit 4).** The run does not continue silently on the new version. Because
  the auto-update switch did not work (section 2), a new agy release during a 15 to 25 hour run is likely. Ruling (default taken): the
  run stops and the completed whole trial blocks are reported as a partial run under 1.5.26. Moving the pin or
  restoring an old binary would each need a new dated amendment before any further episode runs.
- **Infrastructure failure (exit 5).** Two consecutive episodes in which no agy call returned SUCCESS are saved as
  `INFRA_*` files, not scored, and stop the run for inspection.
- **Void rule (unchanged).** An episode with any logged tool event is saved as `VOID_*__a1.json`, excluded from
  scoring and re-run once; a second void is recorded as `void_final`. A restart after a crash between the two
  attempts runs attempt 2 only. Void counts are reported per cell; more than 5% void for the arm means H4 is reported
  as not testable (ruling 1 of amendment b).
- **Clean stop.** `SIGTERM`, `SIGINT` or a file named `STOP` in the output directory finishes the current episode
  and exits 0.

### 8. Driver, run command and dry-run

`r3_harness/run_r3.py`, started as
`nohup python3 r3_harness/run_r3.py --manifest r3_freeze_candidate/run_manifest.json --out r3_run > r3_run/nohup.out 2>&1 &`
and safe to restart with the same command. Output in `r3_run/`: one episode JSON per finished episode named like
the harness (`agy__gemini-4-hydrogen-high__{hunt}__{level}x__{condition}__t{trial}.json`), `VOID_*` and `INFRA_*`
files, `run.log` (one JSON line per episode attempt), `driver.log`, and `state.json`. The dry-run with a stub backend
(no agy calls) is in `r3_freeze_candidate/dryrun/`; results are in `DRYRUN-RESULTS.md` there.

### 9. Hash table

Produced by `r3_freeze_candidate/make_hashes.py` (full detail in `hashes.json`). sha256 unless stated. Re-run it
immediately before the freeze commit; any file edited after this table is produced changes its row.

| Item | sha256 |
| --- | --- |
| `r3_freeze_candidate/hunts.json` | d66dea92bb6411720e8b2b45e4a3ddc4828521ebc55e300d00f660bfbd229038 |
| `r3_freeze_candidate/gold.json` | 6905b9504b7e9be14e8d6e3725fe15d6f3aa879dac20e172277b54bd24e3635c |
| `prompts/answer_schema.json` | 729064bb290971b8d534d6ec3edbd629807beeef33792d725a8865cd5045a286 |
| `prompts/nodata.txt` | eeb34a6faa0ebe3722bcbc5fd99bdbfb1e57abd4af18c2f07e6b6062778951a7 |
| `prompts/system.txt` | 9c24a267ea1899a95ace27ba3beee34488ee5c7f1fc481f4b6ed6380762dd43c |
| `prompts/tools.json` | d46755cbe655944c661de8f8571ad98c70910cdb4bc936a88cf534dd3987d96e |
| `prompts/tools_pilot.json` (not used in the scored run) | 32d309ab17466416c7248398ac8d5eb05dcfb6a91aef4a090b8fbf68692aa960 |
| `r3_harness/harness.py` | 71d8ebbb08c579379d269a51d79672a75d10f47b034f6e6c1ce579decceaf90e |
| `r3_harness/run_r3.py` | 2cfb132e314ca5d350d12b18032b90daa3e01e2f89c62c56ffde315b8f5cf86e |
| `r3_freeze_candidate/run_manifest.json` | 750ba1c7a8c037f29124cbd8fbf07d633b2706ab280654bd11fff2732ea51ef5 |
| agy deny settings JSON passed with `--settings` (`harness.AGY_DENY`, 13 rules) | 2780f258bb16443729d798a543e68f63c04f790e71c97ed6ea390caded1201f4 |
| agy binary `/home/jerem/.local/bin/agy` (1.5.26) | e3750a6a1ff2fe9270e1ba85fecb3299e425aea6c372b8cc3ae4781803c83d82 |
| APT29 store as files (11 parquet files, sorted by name, symlinks resolved to `/mnt/e/sdw-lab-benchmarks-assets/ocsf-context-collapse-apt29/_work/store_f`; aggregate of `name:sha256` lines) | d75a7cc7f9db1e2f4af952b2c00f0b50ac20aa4f2bf9ea1f8a324a3db974c0a1 |
| APT29 store as loaded (clock fix applied; aggregate of per-table logical md5) | 9297b4922ebd91c7497e6defb1c77ab9167f8ae0c69d05677d4402ab3b053606 |
| testbed `vol1x` / `vol4x` / `vol16x` stores | re-checked against `volume_levels.json`: every table's row count and logical md5 matches, each `level.json` generator fingerprint equals `sha256_fingerprint` (46af223b..., 3fe30400..., ef5b3a90...) and the chain-rows fingerprint equals `ea2fb982...`; per-file hashes in `hashes.json` |

The APT29 "as loaded" fingerprint is the more meaningful one for reproduction, because it covers the clock fix and
the dropped `_ingest_ms` and `_host` columns; the file-level hash covers the bytes on disk.
