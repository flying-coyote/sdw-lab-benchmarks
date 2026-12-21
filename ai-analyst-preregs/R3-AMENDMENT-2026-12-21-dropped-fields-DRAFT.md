---
type: benchmark-spec
title: "R3 amendment (DRAFT, UNFROZEN): dropped-field arms N1, N2 and field retention"
created: 2026-12-21
amends: R3.md (adds arms; changes nothing frozen)
status: DRAFT-unfrozen-awaiting-owner-review
tags: [pre-registration, amendment, ai-analyst, store-n, telemetry-quality, defensive-eval, draft]
---

# R3 dropped-field arms: DRAFT

**This file is unfrozen.** Written 2026-12-21 by an agent after the owner said to run the defensive
security-data benchmark "sooner" rather than wait for the open-source merges. No episode has run. The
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

## 6. Freeze steps (after owner review)

1. Owner reads this file, edits it, and approves.
2. Run `store_n.py 1` and `recoverability.py --level 1` and commit the recoverability JSON before any episode.
3. Hash this file, `r3_dropped_fields/*.py` and `r3_dropped_fields/prompts/*` into a dated freeze line.
4. Dry run: `run_dropped_fields.py --arm N1 --backend stub --trials 1` and `--arm N2`.
5. Live runs in the order T3, N1, N2, watching the Gemini quota as R3 did.
