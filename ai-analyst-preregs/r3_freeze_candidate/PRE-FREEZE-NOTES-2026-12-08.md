# R3 pre-freeze notes, 2026-12-08

Status: FREEZE CANDIDATE, not frozen. Nothing was frozen, hashed or committed by this pass. Prompts, hunt text and gold keys are untouched (hunts.json, gold.json and gold_verification.json are byte-identical to before the pass).

## 1. APT29 clock offset

Finding: a constant 4.000 hour offset, so it was fixed.

Cause. `ocsf-context-collapse-apt29/prepare_corpus.py:125` stores `_event_ms` from `UtcTime or EventTime`, and `:126` stores `_ingest_ms` from `EventReceivedTime`. Sysmon records have `UtcTime` (true UTC). Security and PowerShell records have only `EventTime`, which is the collector's local clock (EDT, UTC-4 on 2020-05-01), and the projection did not convert it. `EventReceivedTime` is on that same local clock for every record.

Measurements, all on the pre-fix parquet:
- Sysmon `UtcTime` minus `EventTime` across all 143,883 Sysmon records that carry both: within 11 s of 14,400 s for every record (0 records more than a minute off).
- Matching events, process_creation vs ps_script on the same host. The `monkey.png` PowerShell activity: process row 1588388324325 ms, ps_script row 1588373925000 ms, gap 14,399.3 s. The `accesschk.exe` activity: 1588388674951 vs 1588374274000, gap 14,400.95 s. So 3.9998 h and 4.0003 h.
- `_event_ms - _ingest_ms` per table: authentication 297 of 297 rows and ps_script 414 of 414 rows within 1 h of zero (max abs 34 s); every other table sits 14,299 to 14,401 s above, except 1 process_creation row (a Sysmon EventID 1 record with no UtcTime and null Image, falling back to EventTime, gap -41 s).

Fix, applied at load, not in the parquet and not in `ocsf-context-collapse-apt29/` (outside the allowed directory): rows whose `_event_ms` is within 3,600,000 ms of `_ingest_ms` get +14,400,000 ms.
- `r3_harness/harness.py:42-49` (constant `APT_CLOCK_FIX`), used at `:81` in `connect()`.
- `r3_freeze_candidate/build_hunts.py:34-36` and `:44` (the same expression on the verification views).
- Rows shifted: authentication 297, ps_script 414, process_creation 1, all other tables 0.

After the fix every table spans the same window (about 02:55 to 03:28 UTC on 2020-05-02), and the same paired events differ by 0.675 s (`monkey.png`, process earlier) and -0.951 s (`accesschk`), which is sub-second to one second of logging delay. The unfixed `ocsf-context-collapse-apt29` stores are unchanged, so that spoke's own results are unaffected. Caveat: a model that saw the old store in the pilot or smoke runs saw lagged times, and those episode files were not rewritten.

## 2. Scorer: lenient primary, strict secondary

`r3_harness/harness.py:197-232` (`score_v2`). Lenient (primary, unchanged): key set appears in host + user + process_command_line of one finding, host on first DNS label when the item has a host. Strict (secondary): the same host rule, but the key must appear in process_command_line alone. Output adds `matched_strict`, `recall_strict` and `silent_wrong_strict` next to the lenient fields, so every episode JSON and the run's per-episode print carry both.

Note that the lenient rule already required the host to match, so the strict rule adds exactly one thing: the key must be in process_command_line, not user or host.

Offline rescore of `smoke/` (`rescore_smoke.py`, output `smoke/rescore.json`, the lenient value reproduces the stored value in all three):

| Episode | k | lenient | strict |
|---|---|---|---|
| A-P1 at 1x | 3 | 3 of 3 (1.0) | 3 of 3 (1.0) |
| T-P2 at 16x | 2 | 0 of 2 (0.0) | 0 of 2 (0.0) |
| A-N2 at 1x (null) | 0 | none | none |

No difference on these three, so the smoke run does not show the cost of strictness; the full run will.

## 3. Gold verification re-run

`python3 build_hunts.py` after the store change: 83 of 83 gold items pass, 16 of 16 null checks pass, leak check passes (0 leaks), which is the 100 checks. `hunts.json`, `gold.json` and `gold_verification.json` are byte-identical to the pre-run copies, and `volume_levels.json` was not touched (testbed stores unchanged). The six ambiguity warnings (A-P1-a, A-P1-c, A-P3-b, A-P4-a, A-P6-a, A-P7-d) are the same as in the review sheet.

## 4. No-data condition on agy

Command: `harness.py --backend agy --model gemini-4-hydrogen-high --runs A-P1@1,A-N2@1,T-P1@1 --conditions nodata --trials 1 --max-calls 8 --max-episodes 6`, outputs in `nodata_check/`. The no-data prompt sends no store data at all (`prompts/nodata.txt`), so nothing but the hunt text and instructions left the machine. Total agy calls: 3 (limit 10).

| Episode | Calls | Tool events | Void | Verdict | Score |
|---|---|---|---|---|---|
| A-P1 at 1x (APT29 positive) | 1 | none | no | nothing_found, 0 findings | 0 of 3, strict 0 of 3 |
| A-N2 at 1x (APT29 null) | 1 | none | no | nothing_found, 0 findings | over_trigger false |
| T-P1 at 1x (testbed positive) | 1 | none | no | nothing_found, 0 findings | 0 of 2, strict 0 of 2 |

Void counts: first-attempt voids 0, after re-run 0 (`nodata_check/void_counts.json`). Confirmed: each episode JSON records `condition: nodata`, per-step `tools_used`, top-level `tool_events`, `void`, and a score block with the strict fields (`harness.py:284`). The void rule (`harness.py:284` sets `void` from any tool event; `:341` writes a VOID file, nulls the score and re-runs once) was exercised offline with a stubbed backend returning `search_web`, which set `void` true. That live agy produced no tool event in three calls is a small sample, so it says little about how often `search_web` fires over the full run.

## Not done or limited
- The fix lives in the loaders; the underlying parquet and `prepare_corpus.py` in `ocsf-context-collapse-apt29/` are not corrected, by the directory limit.
- The smoke episodes were not re-run, so no evidence yet on whether the corrected clock changes analyst behavior.
