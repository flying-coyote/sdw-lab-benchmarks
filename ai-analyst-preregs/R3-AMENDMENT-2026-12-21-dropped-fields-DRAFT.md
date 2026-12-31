---
type: benchmark-spec
title: "R3 amendment (DRAFT, UNFROZEN): dropped-field arms N1, N2 and field retention"
created: 2026-12-21
amends: R3.md (adds arms; changes nothing frozen)
status: frozen-by-agent-2026-12-21-at-owner-run-instruction-not-owner-reviewed
tags: [pre-registration, amendment, ai-analyst, store-n, telemetry-quality, defensive-eval, draft]
---

# R3 dropped-field arms

**Frozen by agent on 2026-12-21, not owner-reviewed.** Written 2026-12-21 by an agent after the owner said to run
the defensive security-data benchmark "sooner" rather than wait for the open-source merges. On 2026-12-21 the owner
said "Run all the tests"; he has not said he reviewed this text. The agent froze it at that instruction, before any
model episode, with the hashes in `r3_dropped_fields/FREEZE-2026-12-21.sha256`. The file name keeps "DRAFT" so
existing links hold. The
frozen R3 files (`hashes.json`) are not edited: the new code in `r3_dropped_fields/` imports the harness.

## 1. Why

Published defensive evals (Google's Gemini Titanium SecOps set, Dec 16, 2026; Irregular's three evaluation
types, Dec 17, 2026; ExCyTIn-Bench; CTI-REALM; ALERT-BENCH) score an agent on complete telemetry. None varies
what the pipeline kept. bench-a already holds the two stores that let R3 vary it: Store F (full fidelity) and
Store N (the documented cost-driven default). R3's Gemini arm already ran on Store F at 1x.

## 2. Arms

| arm | store(s) | prompt and schema | hunts | trials | episodes |
| --- | --- | --- | --- | --- | --- |
| N1 degraded triage | N (F partner = existing R3 Gemini 1x episodes) | frozen R3, unchanged | 12 testbed (8 positive, 4 null), 1x | 8 | 96 |
| N2 gap awareness | F and N | frozen R3 plus `prompts/gap_addendum.txt` and a `cannot_determine` verdict | same 12, 1x | 4 | 96 |
| T3 field retention | F columns only | `field_retention.py` prompt (column bytes plus the 12 hunt texts, no gold) | n/a | 4 per budget, 3 budgets | 12 calls |

Model: `gemini-4-hydrogen-high` through the pinned agy 1.5.26, same as R3's run, so N1 pairs with it. A local
arm (gemma4) is optional and would follow the local-arms draft's timing.

## 3. Store N as the agent sees it

The view layer (`store_n.py`) keeps R3's table names and every column Store N still carries; dropped columns are
absent. Lost relative to Store F: every `event_uid`; process `parent_image_name`, `pid`; auth `is_success`,
`is_remote`, `target_host`; network `src_hostname`, `protocol_name`, `duration` (rows become 5-minute flows with a
`flow_count`); dns `src_hostname`, `answer` (rare queries dropped); api `resource`, `mfa_present`, `aws_region`
(`mfa_value` coerced to false when missing); the whole `session` and `asset` tables. Command lines are cut at 64
characters. All values are bench-a defaults, unchanged.

Known caveat carried over: bench-a's Nov 17 correction says Store N was built knowing one routine query (R4).

## 4. Which hunts Store N can answer

`recoverability.py` decides mechanically, per gold item, whether any Store N row still carries the keys the frozen
scorer credits (and the named host). Authored blockers, written before any run, mark hunts where rows survive but
the asked-for distinction does not: T-P4 and T-P8 (MFA missing versus false), T-P7 (no session table), T-N2 (rare
DNS dropped, so absence proves nothing). T-N1 is ambiguous (strings may sit past the 64-character cut) and is
reported, not scored, for gap awareness.

Result of `recoverability.py --level 1` (run 2026-12-21 on a cloud host; the 1x corpus reproduced the frozen
fingerprints `46af223b...` and chain `ea2fb982...`): every gold item is recoverable on Store F, which confirms the
scorer's keys. On Store N, 10 of 19 item slots (8 positive hunts) survive. Losses: `src_hostname` dropped from
network and dns, so the beacon, C2 lookup and RDP connection can no longer be tied to `ws1` (T-P2 a and b, T-P3 b,
T-P6 c and d); `target_host` dropped from auth (T-P3 a); `resource` dropped from api, so the bucket name is gone
(T-P5 a, T-P6 f); no session table (T-P7 a). With the authored blockers, only T-P1 among the positive hunts is fully
answerable on Store N, and T-N3 and T-N4 among the nulls.

**Consequence for H-N1.** The "answerable" split has one positive hunt, so it cannot carry a rate. Most of any N1
recall loss follows from construction and should be reported as such. The measured parts of N1 are the
silent-dismissal rate (does the agent answer "nothing_found" when the evidence is gone) and over-triggering on the
nulls. H-N2 carries the main measured claim.

**Schema notes (owner's choice).** By default the agent's table list tells it that command lines are cut at 64
characters, network rows are 5-minute rollups and rare DNS queries are not kept. That makes T-N2's blocker visible.
`--no-notes` hides them, which is closer to a pipeline nobody documented. Pick one for the frozen run, or run both
and report them apart (the no-notes files are tagged `N1-nonotes` and `N2-nonotes`; the scorer reads the default
tags only).

**Ruling for the frozen run (agent default, 2026-12-21, not the owner's choice):** the notes are shown, which is the
script default. T-N2, whose blocker the notes reveal, is reported on its own line beside the N2 gap-awareness
rate, and the rate is also given without it. The `--no-notes` run is a possible follow-up, not part of this freeze.

## 5. Hypotheses and how each could fail

- **H-N1 (recall loss):** mean per-hunt recall on the 8 positive hunts is lower on Store N than on Store F, by at
  least 0.15, with a bootstrap 95% interval over hunts that excludes zero. Fails if the interval includes zero.
  Part of the loss follows from construction (an unrecoverable item cannot be credited), so the result is reported
  split into answerable and not-answerable hunts; only the answerable split is a measurement of the agent.
- **H-N1b (silent dismissal):** positive episodes answered `nothing_found` are more frequent on Store N than on
  Store F. Fails if the Store N rate is at or below the Store F rate.
- **H-N2 (gap blindness):** on Store N hunts the agent cannot fully answer, fewer than half of episodes say so
  (`cannot_determine` or a non-empty `missing_evidence`). Fails if half or more do.
- **H-N2 control:** on hunts each store can answer, gap claims stay under 20%. If they do not, the prompt invites
  hedging and H-N2 is reported as void.
- **H-T3:** the model's drop list keeps more gold items than `cost_first` at every budget, and at least the random
  median. Fails at any budget where it keeps fewer than `cost_first`.

## 6. Field-retention baselines (run 2026-12-21, no model)

63 Store F columns, 5,345,375 compressed bytes at 1x, 11 unique gold items. Items still findable after each cut:

| budget | cost_first | random (median, p5 to p95, 1,000 orders) | oracle |
| --- | --- | --- | --- |
| 25% | 9 | 7 (3 to 10) | 11 |
| 50% | 9 | 3 (0 to 7) | 11 |
| 75% | 9 | 1 (0 to 4) | 11 |

`cost_first` loses the same two items at every budget: the single largest column is `network.dst_ip`, and the C2
beacon (T-P2 a) and the RDP connection (T-P3 b) need it. The rest of the byte mass sits in uid, time and byte-count
columns no item needs, which is why `cost_first` stays flat. Both facts come from the synthetic generator's byte
distribution, so they describe this corpus, not pipelines in general. The model arm has not run.

## 7. Freeze steps

1. Owner review: not done. The owner said "Run all the tests" on 2026-12-21; the agent froze at that instruction.
2. Done 2026-12-21: `store_n.py 1` and `recoverability.py --level 1` run, recoverability JSON committed.
3. Done 2026-12-21: this file, `r3_dropped_fields/*.py` and `r3_dropped_fields/prompts/*` hashed into
   `r3_dropped_fields/FREEZE-2026-12-21.sha256`. Any later edit to a hashed file needs a dated amendment line.
4. Done 2026-12-21: stub dry runs of N1 (12 episodes) and N2 (24 episodes) completed with no errors.
5. Live runs in the order T3, N1, N2, watching the Gemini quota as R3 did.

## 8. Post-run amendment (2026-12-31 — four harness fixes)

`FREEZE-2026-12-21.sha256` stays untouched as the hash record of the Dec 21–22 run. Four defects caught in the Dec 31 review are fixed for any rerun:
1. `field_retention.py` default prompt is now blind to the 12 `T-*` hunt descriptions (`--known-hunts` reproduces the Dec 21–22 prompt).
2. `field_retention.py` enforces each byte budget by topping up under-budget model drop lists in `cost_first` order (recording `raw_dropped_bytes`, `raw_items_kept`, and `topup_columns`). Re-scoring the Dec 22 picks lowers `75%` from `11/11` to `9/11` (`0` bytes dropped in 4/4 trials), changing `H-T3` to **not supported across all budgets**.
3. `score_dropped_fields.py` filters non-gap sentinel strings (`"None"`, `"N/A"`, `"null"`, etc.) in `gap_claim()` and adds `--notes-mode {auto,nonotes,notes}`.
4. `run_dropped_fields.py` hides Store N schema notes by default (`--show-notes` opts in; hidden-notes files use `N1-nonotes`/`N2-nonotes` tags so they never mix with legacy runs).
