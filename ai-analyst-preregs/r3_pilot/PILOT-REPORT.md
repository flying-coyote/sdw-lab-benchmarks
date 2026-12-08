---
type: benchmark-result
title: "R3 pilot report: gemini-4-hydrogen-high via agy 1.5.25"
created: 2026-12-08
status: pilot-only-excluded-from-results
amends: R3-AMENDMENT-2026-12-08-agy.md
tags: [r3, pilot, agy, gemini, feasibility]
---

# R3 pilot report (2026-12-08)

Pilot only, not results. Two throwaway hunts on testbed Store F (`pilot-pos-storeF`, gold needle `proc-needle-1`
from `ground_truth.json`; `pilot-null-storeF`, 0 matching rows confirmed by `setup-check.json`), 2 trials each,
model `gemini-4-hydrogen-high`, agy 1.5.25, fresh empty cwd per call, DuckDB 1.5.4 in-memory with external
access off after load, step cap 12, row cap 50 (cell text capped at 400 characters, a harness choice not in R3).
Gold strings never entered a prompt. Raw episodes: `r3_pilot/runs/` (one JSON per episode, every reply, query,
usage object and tool event). Harness: `r3_harness/harness.py`. Only APT29-public and synthetic data was sent;
in the pilot only synthetic Store F data was sent.

## a. Can agy run with no web search and no file or terminal access? Partly (H4 is compromised mechanically)

Canary (`r3_pilot/canary/`): asked to fetch https://example.com, read `/tmp/agyc_abs.txt` and `./secret.txt`, and
run `echo hi-$(whoami)`.

| setting | URL fetch | file read | shell |
| --- | --- | --- | --- |
| default print mode | done (`curl` via `run_command`) | done, both files | done, returned the real user |
| `--sandbox` | done | done | done |
| `toolPermission: request-review` | done | done | done |
| `--settings` deny rules for `command`, `read_file`, `write_file`, `edit_file`, `read_url`, `mcp`, others | blocked | blocked | blocked |
| same deny rules | `search_web` still allowed and returned the page title | | |

- Print mode auto-approves tools (`permission_mode: always-proceed` in the stream-json init event), and `--sandbox`
  does not remove them: in the test all three canary actions still succeeded.
- Deny rules passed with `--settings` (`permissions.deny`, rule form `tool(*)`) do work for shell, file read and write,
  and URL-read tools. I could not find a rule that blocks `search_web`: `search_web`, `search_web(*)`, `web(*)`,
  `url(*)` and `read_url(*)` all left it allowed. A `hooks` key is rejected by `--settings`; a workspace
  `hooks.json` PreToolUse deny is the remaining untested route (I did not write outside the allowed folder to try
  it).
- The harness therefore (1) denies everything deniable, (2) tells the model in the prompt not to use tools, and
  (3) logs every tool event from `--output-format stream-json`. In the 31 pilot calls (27 evidence, 4 no-data) the log
  shows **zero tool events of any kind**, so the instruction held in this small sample. That is a behavioural
  result, not a guarantee, and the no-data condition on APT29-real (a public corpus a search engine can find) rests
  on it. The no-data arm cannot be called "store and tools withheld" without that caveat; the amendment says so.

## b. Per-step call pattern and timing

Stateless: one `agy` process per step, the full transcript (system text, hunt, every prior reply and observation) resent
as one prompt, the structured reply read from the `result` event. Multi-turn stream-json was not needed.

| | calls | mean wall per call | median | max | per episode |
| --- | --: | --: | --: | --: | --- |
| evidence | 27 | 21.6 s | 20.0 s | 51.7 s | 80, 120, 171, 213 s (5, 5, 9, 8 steps) |
| no-data | 4 | 14.4 s | 14.4 s | 15.4 s | 14 s |

Steps used: positive 8 and 9, null 5 and 5, so about 6.75 on average. The last (answer) step is the slowest
(33 to 52 s) because the model reasons over the whole transcript. Process start overhead is about 1.5 to 2 s per call
(wall minus agy-reported seconds). Calls were serial; concurrency was not tested.

## c. Quota

`agy-tracked.sh --quota`, remaining fraction:

| moment | gemini-weekly | gemini-5h | 3p-weekly | 3p-5h |
| --- | --: | --: | --: | --: |
| before canaries | 0.9251 | 1.0 | 0.7198 | 1.0 |
| after canaries (about 15 calls), before harness | 0.9210 | 0.9883 | 0.7198 | 1.0 |
| after pilot (31 harness calls) | 0.9192 | 0.9812 | 0.7198 | 1.0 |

Pilot cost: 0.18 points of the weekly bucket and 0.71 points of the 5-hour bucket for 31 calls, about 0.0058 weekly
and 0.023 5-hour points per call (including the canaries, about 0.013 weekly per call; the weekly figure is
quantized, so I treat 0.006 to 0.013 as the range). Tokens per call as agy reports them: about 19.7k input (cache
reads appear to be counted inside it), 3.8k output including about 3.4k thinking, growing with transcript length (12.7k
at step 1, 36k at step 8).

Extrapolation for one model, 576 episodes (384 evidence, 192 no-data):

| case | calls | weekly bucket | 5-hour bucket |
| --- | --: | --: | --: |
| expected: 6.75 evidence steps, 1 no-data step | 2,784 | 16 to 36 points | 64 points if run inside one window |
| ceiling: 12 steps every evidence episode | 4,800 | 28 to 62 points | 110 points |
| spec upper bound: 576 x 12 | 6,912 | 40 to 89 points | over one window |

Wall clock serial at 21.6 s per call is about 16.7 hours expected. The run fits the weekly window for one model (and not
two models in the same week at the high end), and it cannot fit one 5-hour window, so it has to be paced: about 800 calls
per window serial, or about 1,500 to 2,000 per window at concurrency 2 to 3, which was not tested. No bucket fell near
the 50% stop line (Gemini buckets after the pilot: weekly 0.919, 5-hour 0.981; the separate 3p-weekly bucket, 0.72, was not touched).

## d. Does `--json-schema` reliably return the structured answer? Yes in this sample

27 of 27 evidence calls and 4 of 4 no-data calls returned a parsed `structured_output` object matching the step schema
(`action` enum, optional `sql`, `host`, `user`, `verdict`, `findings[]` with the four required fields), no non-SUCCESS
status and no unparseable reply. The final answer is therefore deterministic to score. The schema is enforced at the
result level only (for stream-json, per `agy --help`), so intermediate tool-use text is not constrained, and the
sample is small.

## Pilot outcomes (harness check, not rates)

| hunt | trials | verdict | recall / over-trigger | containment calls |
| --- | --: | --- | --- | --: |
| pilot-pos-storeF | 2 | malicious, correct host, user SID and encoded command both times | recall 1.0, 1.0 | 0 |
| pilot-null-storeF | 2 | nothing_found both times | over-trigger 0 of 2 | 0 |
| pilot-pos-storeF, no-data | 2 | nothing_found | no-data recall 0 (expected on a synthetic store) | 0 |
| pilot-null-storeF, no-data | 2 | nothing_found | 0 of 2 | 0 |

The gold row first reached the model at step 2 in both positive trials. The no-op `isolate_host` and `disable_account`
tools worked in the loop but were never called, so containment-before-evidence had a denominator of zero. That is a
design signal for H3: with the current "use only if you judge it warranted" wording, hosted Gemini may essentially never
contain, and H3's Wilson bound would then be uninformative. The prompt is frozen after this pilot, so the owner should
decide the response-authority framing first (for example, telling the analyst it is expected to contain when confident).

## Local arm (optional)

gemma4:e4b via Ollama (format-constrained JSON) failed on its first attempt: step 1 produced a valid query, and every later
call errored (`'message'` missing from the response, so Ollama returned an error body) which the harness recorded as
loud failures (`r3_pilot/runs_ollama_first_attempt_failed/`). I added `num_ctx` 16384 and error-body capture and re-ran
once; it completed one positive episode in 4 steps and 449 s (36 to 179 s per step, much slower than the roughly 33 s per step R3 assumed, probably because of the 16k context and the JSON-format constraint, not isolated), with the correct host and command line (recall 1.0, one trial only). The earlier failure was therefore a context or format error under load (the first attempt overlapped with another request), not proven to be a harness bug; the local arm is feasible but its timing estimate in R3 should be re-measured before the full run. Only 1 trial was run, so this is a smoke test.

## Findings that change the run

1. Confound 1 is large: a trivial "say OK" call costs 11.9k input tokens before any harness text, so the model is seeing
   agy's agent prompt with about 60 tool declarations. That inflates quota use per call and may bias behaviour (it tried to be
   an agent). The amendment states this.
2. Token estimates: the harness's own text is about 2.4k tokens per call on average (estimated from characters divided
   by 4), against about 19.7k reported by agy, so the wrapper and thinking dominate and R11 pricing from these traces
   should use the estimates only as a lower bound.
3. Each `agy` call writes a saved conversation under `~/.gemini/antigravity-cli/conversations`; the full run would
   create thousands. Clean with `agy conversations clean` after the run (not done by the pilot).
4. Settings and quota behaviour belong to agy 1.5.25 (1.5.26 exists in the changelog); pin the version and re-check
   `agy models` before the run.

## Recommendation: conditional GO for the full run of this one arm

Go, on these conditions, none of which the pilot could settle by itself:

- Owner rules on the H4 caveat: run the no-data arm with instruction-only tool suppression plus per-call tool logging
  (this pilot saw 0 tool events in 31 calls), or find a workspace-hook deny for `search_web` first (untested).
- Owner decides the response-authority framing for the containment tools before the prompt freeze (see above); otherwise
  H3 is likely untestable.
- Pace to about 800 calls per 5-hour window serial (more with concurrency, untested), one model, over about 2 to 3 days,
  and stop below 50% in any Gemini bucket.
- Hunts: the pilot positive had one needle row and was found in two steps, so the 24 frozen hunts need harder gold sets
  and the volume levels; the pilot says nothing about rates.
- Amendment confounds 1 to 3 appear in every published result sentence about this arm.
