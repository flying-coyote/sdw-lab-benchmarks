---
type: benchmark-spec
title: "R3 amendment (DRAFT, UNFROZEN): local arms and H5, re-measured timing and design options"
created: 2026-12-11
amends: R3.md, R3-AMENDMENT-2026-12-08b-rulings.md item 3
status: frozen-owner-chosen
chosen_option: G (auto-fallback from E after 2026-12-30 32k step-12 pre-run check)
updated: 2026-12-30
tags: [pre-registration, amendment, ai-analyst, local-models, ollama, draft]
---

# R3 local-arms amendment: Option G (frozen 2026-12-30, fallback from Option E)

**Owner decision & freeze (2026-12-30).** The owner accepted **Option E** (`gemma4:26b`, `1x`, `4` trials, `num_ctx: 32768`, `num_thread: 7`) **gated on the 1-call `32k` step-12 pre-run check**, with automatic fallback to **Option G** (`compact_last_n: 3`, `num_ctx: 16384`, `num_thread: 7`) if the check tripped. The pre-run check ran 2026-12-30 (Appendix A) and **tripped the fallback rule** (`wall_s / fit_s = 1.802× > 1.5×`; cold-rate projection `329.5 h > 300 h`; max projected `1x` prompt `54,239` tokens `> 32,768`). Per owner ruling, this amendment therefore freezes **Option G** (labelled secondary design — compacted transcript, not like-for-like context with the Gemini arm) with Ollama `0.40.18` and `gemma4:26b` digest `001e5dafc3c7` (`gemma4:e4b` digest `dc35e8d9c606` also recorded). Hashes live in `R3-AMENDMENT-2026-12-30-local-freeze.md`. Written originally 2026-12-11 from `r3-timing/`.

## 1. What the 2026-12-08b ruling left open

`R3-AMENDMENT-2026-12-08b-rulings.md` item 3 ran only the Gemini arm because one pilot step on gemma4:e4b took about
112 s against the 33 s per step that `R3.md` assumed, which would put the two required local arms (gemma4:e4b and
gemma4:26b) past 300 hours serial. The local arms and H5 wait for a re-measured estimate and this separate amendment.
H5 as written compares hosted-primary with gemma4:26b at 1x on each stratum; the hosted-primary arm that actually ran is
`gemini-4-hydrogen-high` via agy 1.5.26, not Sonnet 5.5, so H5 would now read "Gemini arm minus gemma4:26b".

## 2. Measured timing

**Method.** `probe.py` (same directory) replays real Gemini-arm transcripts (`r3_run/agy__*__t1.json`: the same
`harness.build_system` prompt, the same SQL, observations re-generated through `harness.run_query` against the frozen
stores) to build prompts of realistic size, then times one Ollama `/api/chat` call each, using the harness settings
(`format` = answer schema, `num_ctx` 16384, default sampling) with one deviation: `num_thread` 7 (owner cap; the frozen
harness does not set it). Sample points: step 1, step 6 and step 12 of A-P1 (APT29, 1x) and T-P3 (testbed, 1x),
step 12 of T-P3 at 16x, and one no-data prompt, 3 reps per point for e4b and 2 for 26b. Wall time is client-side
`perf_counter`. Not scored, no gold, no containment logic.

**Hardware state.** Ryzen 7 5800H, 14 logical CPUs, 47 GB RAM, WSL2, Ollama 0.40.18 (llama.cpp runner, 100% CPU, no
GPU), load average 0.5 before and about 9 to 10 during (the probe plus Ollama's own threads), nothing else heavy. One
stray 10-token request of mine was sent to Ollama while the e4b probe ran (it was queued behind a call that returned in
under 0.1 s, so I believe it did not disturb any timed call, but I flag it). An earlier overlapping smoke run was
discarded (`contaminated_discarded.*`, `smoke_discarded.jsonl`).

**Model identity caveat.** The Ollama models on disk are not the ones `R3.md` pinned: e4b is digest `dc35e8d9c606`
(R3.md: `c6eb396dbd59`), 26b is `001e5dafc3c7` (R3.md: `5571076f3d70`), and Ollama is 0.40.18 (R3.md: 0.20.6). Both
digests are locally built Gemma-4 GGUFs (Q4_K_M, per `ollama show` parent paths). Any local arm needs the digests
re-pinned in the freeze. I checked provenance only to the extent that both are Gemma-family (not Chinese-origin).

| point | prompt tokens (actual) | gemma4:e4b wall s (n=3, each rep) | gemma4:26b wall s (n=2) |
| --- | --: | --- | --- |
| step 1, A-P1 | 695 | 39, 25, 32 (mean 32, sd 6) | not run |
| step 1, T-P3 | 538 | 35, 27, 27 (mean 29, sd 4) | 64, 74 (mean 69) |
| step 6, T-P3 | 10,154 | 291, 353, 194 (mean 279, sd 66) | 508, 346 (mean 427) |
| step 6, A-P1 | 13,483 | 455, 229, 385 (mean 356, sd 94) | one call hit my 900 s read timeout (>=900 s); not retried |
| step 12, A-P1 / T-P3 1x / T-P3 16x | over 16,384 | context overflow error, 9 of 9 calls | not run |
| no-data | 153 | 35, 28, 37 (mean 33, sd 4) | 170, 88 (mean 129) |

Reading it:

- The 33 s per step in `R3.md` is the cost of step 1 (a prompt under 1k tokens). Step cost grows roughly linearly with
  the resent transcript, about 27 s + 0.026 s per prompt token for e4b and about 49 s + 0.037 s per token for 26b (a
  two-point fit on step 1 and the T-P3 step 6 point, which the A-P1 point at 13.5k tokens agrees with for e4b). Output is
  1,000 to 2,500 tokens per mid-episode step at about 6 to 7 tokens/s, which is most of the time; prefill is about
  70 tokens/s.
- Reps after the first benefit from Ollama's prompt cache (prompt eval fell from 194 s to 0.1 s on A-P1 step 6), so the
  means mix one cold and two warm calls. In the real loop each step's prefix is cached from the previous step, so the
  mean is the right order of magnitude, but the cold figures (A-P1 step 6: 455 s; 26b T-P3 step 6: 508 s) are the
  conservative ones. Spread is large (sd roughly 25 to 30% of the mean at step 6), so every hour figure below is good to
  about plus or minus 30%.
- **The frozen 16,384-token context does not fit the transcripts.** The harness resends the whole transcript each step.
  The estimator in `harness.est_tokens` (characters / 4) undercounts Gemma tokens by about 2x on SQL and JSON (A-P1 step
  6: estimated 7,054, actual 13,483). Replaying the 384 Gemini evidence trajectories at 2x, about 88% would exceed the
  context before their answer step, and every step after the overflow returns an error that the harness logs as an
  unparseable reply. A local arm run exactly as frozen would therefore be mostly loud (step-cap or no answer)
  episodes, not a measurement of recall or over-triggering. This is a second reason, beyond speed, that the local arms
  cannot be run as written.
- Gemini episodes averaged 11.8 steps (not the 8 `R3.md` assumed). A local model may stop earlier or later, so step
  counts below are the Gemini counts, an assumption.

## 3. Serial hours

Method: per-step time from the fits above, applied to the actual per-step prompt sizes of the 384 Gemini evidence
trajectories (estimator x 2.0), 12 hunts per stratum, plus no-data episodes at the measured one-step time. Two
conditions: "as frozen" (16,384 context; an episode ends at the overflow step, which is why those hours look small and
why 88% of the episodes would be loud) and "answerable" (the context raised, for example `num_ctx` 32,768, so no episode
overflows; the per-step times beyond 16k are extrapolated from the linear fit and **not measured**, and the KV cache
for 26b at 32k is untested on this host).

| option | design | as frozen (16k) | answerable (32k, extrapolated) |
| --- | --- | --: | --: |
| A | full R3.md: e4b + 26b, 72 cells, 8 trials | 174 + 264 = 438 h (18 d) | 461 + 682 = 1,144 h (48 d) |
| B | e4b + 26b, 72 cells, 4 trials | 87 + 132 = 219 h (9 d) | 231 + 341 = 572 h (24 d) |
| C | e4b + 26b, drop the 4x level, 4 trials | 63 + 97 = 160 h (7 d) | 180 + 267 = 447 h (19 d) |
| D | e4b only, 72 cells, 8 trials | 174 h (7 d) | 461 h (19 d) |
| E | 26b only, 1x on both strata (24 evidence + 24 no-data cells), 4 trials | 59 h (2.4 d) | 194 h (8 d) |
| F | 26b only, 1x, 8 trials, no no-data | 110 h (4.6 d) | 381 h (16 d) |
| G | E with transcript compaction (keep system, hunt and last 3 observations, about 4.5k tokens per step), 26b only | n/a | about 70 h (3 d), assumption: not measured |
| G2 | G with e4b as well | n/a | about 120 h (5 d), assumption: not measured |

What each can and cannot test:

- **A** is the only option that answers H1 for "every model" and H2 for "every arm" as `R3.md` words them, and it is not
  feasible (over 6 weeks serial at a usable context).
- **B, C** keep both models and H1 and H2 per local model but with 4 trials the verdict-flip rate and the per-hunt
  intervals are about 40% wider; C also loses the 4x midpoint of the volume curve (R3.md's stop rule already names 4x
  as the second thing to drop after phi4). Both are still 3 to 3.5 weeks at an answerable context.
- **D** gives the air-gapped floor (H1, H2 for e4b, H4-style contamination on a small model) but H5 is untestable
  without 26b.
- **E, F** exist for H5 (Gemini arm minus gemma4:26b at 1x, per stratum, with hunt-level paired bootstrap, 12 hunts per
  stratum) and for H2 at 1x on 26b (the 12 null hunts at 4 trials give 48 null episodes). They give up H1 for local
  models entirely (no 4x or 16x, so no volume curve) and the second local model. F drops the no-data condition, so it
  cannot say anything about contamination for 26b; E keeps it (about 3 h extra).
- **G, G2** change the instrument: the Gemini arm saw the full transcript, so a compacted local arm differs from it in
  context, and any H5 gap would be confounded with that. Reported as a labelled secondary design, not as a like-for-like
  comparison. Cheapest, and the only one that finishes in days at a context the model actually served.
- None of these runs H3 on a local arm (H3 is hosted-primary only in `R3.md`), and none restores H4 for the hosted arm.

## 4. Recommended default

**Option E, answerable context.** Reasons: H5 is the one hypothesis the Gemini-only run could not touch, and it needs
only gemma4:26b at 1x; 4 trials over 24 hunts is 96 evidence episodes, enough to bootstrap a 10-point gap per stratum
over hunts, which is what the Gemini arm's own intervals rest on; the instrument stays identical to the frozen one
except the context size, so the comparison with the Gemini arm is like-for-like on prompts, tools, scoring and caps; and
194 h is about 8 days serial, which fits in one stretch of overnight runs under the 7-thread cap. What it gives up is
H1 on local models, e4b, and anything below the volume 1x level. Condition the choice on a **pre-run check**: measure
one answerable-context (32k) step 12 and a 26b KV-cache fit before the freeze, because the 194 h is an extrapolation;
if a 32k step 12 costs more than about 1.5x the fit, fall back to G (compaction, clearly labelled) rather than extend
beyond about 300 h. If the owner would rather have a local floor than H5, take D with the same pre-run check.

Open and not recommended to decide by default: running A. The owner picks; nothing runs before then.

## 5. Changes any option needs (all unfrozen until chosen)

- `r3_harness/run_r3.py` registers only `agy` and `stub` backends; `harness.call_ollama` exists but the driver does not
  select it, and it needs `num_thread` 7, the chosen `num_ctx`, a longer client timeout (my probe needed more than
  900 s on one 26b call; use 3,000 s), and a fix so a context-overflow error counts as an infrastructure void to re-run,
  not a scored loud episode.
- `est_tokens` (chars / 4) should be replaced by `prompt_eval_count` from Ollama for any prompt-size bookkeeping.
- Local sampling stays at the Ollama default and is recorded per run (R3.md), the hosted-only token logic is untouched.
- The cell manifest for the chosen option (cells, trials, order, seed) is generated and hashed.

## 6. Freeze steps after the owner picks

1. Owner names the option (A to G2) and the context size; edit this file to that single option and set `status:
   frozen-owner-chosen`.
2. Run the pre-run check in section 4 (one 32k step-12 call, 26b KV fit) and record it as an appendix; apply the
   fall-back rule if it trips.
3. Re-pin the model digests actually served (`ollama show`/`/api/tags`) and the Ollama version; record `num_ctx`,
   `num_thread` 7 and the timeout in the amendment.
4. Implement the driver changes in section 5; dry-run with the stub backend to confirm the manifest.
5. Generate the local `run_manifest` and extend `r3_freeze_candidate/make_hashes.py` output; sha256 this amendment,
   the new manifest, the edited `harness.py` and `run_r3.py` and the (unchanged) prompts, gold and hunts, and write the
   hashes into a new `R3-AMENDMENT-2026-12-1x-local-freeze.md` the way `-08c-freeze.md` does.
6. Check `chronyc tracking` and the rig stamp (R3.md, methodology 7a and 7b) before the timed pass; run serially at 7
   threads, nothing else heavy.
7. Only then start scored local episodes. Report H5 as "Gemini arm (agy 1.5.26) minus gemma4:26b", not as the
   Sonnet-5.5 comparison `R3.md` wrote.

Unfrozen until step 1 is done by the owner.

## Appendix A: 32k step-12 pre-run check (2026-12-30)

Script: `r3-timing/probe_32k_check.py`. Raw log: `r3-timing/probe_32k_gemma4_26b.jsonl`. Replayed `A-P1`, `1x`, step 12 (`agy__gemini-4-hydrogen-high__A-P1__1x__evidence__t1.json`), `num_ctx: 32768`, `num_thread: 7`, `timeout: 3000`, 5 s swap guard (abort at `> 4,096 MiB`).

| Metric | Measured Value |
| --- | --- |
| Model / digest / Ollama | `gemma4:26b` / `001e5dafc3c7` / `0.40.18` |
| `est_prompt_tokens` vs `prompt_eval_count` | `11,326` est vs **`21,804`** actual (`1.925×` undercount) |
| `eval_count` | `2,388` tokens |
| `load_s` | `33.96 s` (`2.2%`) |
| `prompt_eval_s` (cold, uncached) | `976.11 s` (`63.3%`, `22.3 tok/s`) |
| `eval_s` | `531.73 s` (`34.5%`, `4.49 tok/s`, down from `6–7 tok/s` at 10k) |
| `wall_s` | **`1,541.89 s`** (`25.7 min`) |
| §2 fit `49 + 0.037 * prompt_eval_count` | `855.75 s` |
| **`wall_s / fit_s`** | **`1.802×`** (exceeds `1.500×` threshold) |
| Peak swap / min RAM available | `0.5 MiB` / `18,165.5 MiB` (KV cache fits comfortably) |
| Load average before / after | `2.04` / `9.28` |
| Error / status | `null` / `OK` |

**Decision-rule evaluation (Option E → Option G fallback):**
- **KV cache:** PASS (`peak_swap_mb = 0.5 MiB <= 4,096 MiB`; `18.2 GiB` RAM free).
- **Step-12 latency ratio:** **FAIL** (`1.802× > 1.500×`). Note honestly: `prompt_eval_s` (`976.11 s`) is a cold uncached prefill; in a live loop prefix caching cuts repeated prefill, and warm-adjusted projection is `~156.6 h` (vs `~329.5 h` at the cold-measured rate and `193.2 h` under the §2 linear fit).
- **Max 1x transcript length:** Replaying all `192` `1x` Gemini trajectories at `1.925×` gives a max of **`54,239` tokens**, which still exceeds `num_ctx: 32768`.
- **Outcome:** Pre-registered fallback to **Option G** (`gemma4:26b`, `001e5dafc3c7`, `Ollama 0.40.18`, `num_ctx: 16384`, `num_thread: 7`, `timeout: 3000`, `compact_last_n: 3`, `48` cells × `4` trials = `192` episodes). Option G changes context visibility relative to the Gemini arm and must be reported as a labelled secondary design, not a like-for-like comparison.
- **Re-pinned local model digests (2026-12-30 `/api/tags`):** `gemma4:26b` = `001e5dafc3c7` (`18,731,025,629` B), `gemma4:e4b` = `dc35e8d9c606` (`6,583,656,505` B), Ollama `0.40.18`.
