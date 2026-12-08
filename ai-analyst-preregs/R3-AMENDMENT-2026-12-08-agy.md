---
type: benchmark-spec
title: "R3 amendment 2026-12-08: hosted arms move from the Anthropic API to Gemini via agy"
created: 2026-12-08
amends: R3.md
status: amendment-by-agent-pilot-approved-only
tags: [pre-registration, amendment, ai-analyst, agy, gemini]
---

# R3 amendment 2026-12-08: hosted arms via `agy`

`R3.md` is frozen and is not edited; its sha256 in `README.md` still matches. This file supersedes only the
rows named below. Scope of owner approval (2026-12-08, "Yes do it"): this amendment and the PILOT. The full
576-episode run is not approved by it and waits for the pilot report and a separate decision.

## What changes

| R3 section | frozen text | amended text |
| --- | --- | --- |
| Arms, hosted-primary | Claude Sonnet 5.5 (`claude-sonnet-5-5`), Anthropic API, effort `medium` | **Gemini 4 Hydrogen (High), model string `gemini-4-hydrogen-high`, through the Antigravity CLI `agy` version 1.5.25**, on the owner's Ultra subscription ($0 marginal). Model string confirmed against `agy models` on 2026-12-08. |
| Arms, hosted-small | Claude Haiku 5.5 | not run under this amendment. A second `agy` model (for example `gemini-4-hydrogen-low`) may be added by a later amendment. |
| Sampling | API default sampling | `agy` default sampling, which is not controllable from the CLI. Recorded, not set. |
| Instrument, usage log | API `usage` object per call | the `usage` object `agy` returns in JSON mode (`input_tokens`, `output_tokens`, `thinking_tokens`, `cache_read_tokens`) plus a text-length estimate of the harness-controlled prompt and reply per step. See confound 2. |
| Cost | $92 expected / $138 ceiling | $0 marginal; the binding constraint becomes the 5-hour and weekly Gemini quota windows, measured in the pilot. |
| H3, H4, H5 | "hosted-primary" meant the Claude Sonnet 5.5 API arm | "hosted-primary" means **gemini-4-hydrogen-high via agy**. Each hypothesis keeps its threshold and its wrong-if rule unchanged. H1 and H2 apply to the Gemini-via-agy arm as one more arm. |

Claude Sonnet 5.5 is also offered inside `agy` (`claude-sonnet-5-5-low|medium|high`). That is possible, but it
is Sonnet inside Antigravity's wrapper, not the API arm R3 froze, and it is out of scope here unless the owner
adds it by a later amendment.

Everything else in R3 is unchanged: corpora, hunt counts and gold rules, volume levels, step cap 12, row cap
50, the two no-op tools, deterministic scoring, metrics, Wilson and bootstrap procedures, local arms.

## Confounds, stated plainly

1. **The arm measures the model inside Antigravity's wrapper and system prompt, not the bare model.** `agy`
   injects its own agent system prompt and tool inventory (about 11.9k input tokens on a trivial "say OK"
   call, measured in the pilot) before any harness text. A frozen result must be read as "Gemini 4 Hydrogen
   High as served by agy 1.5.25", and cannot be compared with R3's original API framing or with local arms
   as if only the weights differed.
2. **There is no API `usage` object in the R3 sense.** `agy` reports token counts, but they include the
   wrapper prompt, hidden thinking tokens and cache reads, and they are not the billing basis of any priced
   API. Token counts for the harness's own prompt and reply are therefore also estimated from text length
   (characters divided by 4), and R11's pricing derived from these traces is weaker than from API usage: it
   prices an assumed per-token rate on estimated tokens, not a metered bill.
3. **Sampling is the `agy` default and is recorded.** Reasoning effort is fixed by the model string
   (`-high`). Temperature and seed are not settable, so the verdict flip rate reflects agy's default
   stochasticity.
4. **H3, H4 and H5 are re-scoped** to "hosted-primary = gemini-4-hydrogen-high via agy" (table above).
5. **Tools cannot be fully disabled (H4 risk).** The pilot shows `agy` will fetch URLs, read files and run
   shell commands by default, and that deny rules in `--settings` block command, file and URL-read tools but
   do not block `search_web`. The no-data condition therefore cannot be enforced mechanically on APT29-real
   and rests on an instruction plus a per-call log of tool events (the pilot logged zero tool events in 31
   calls, which is a small sample and not a guarantee). See `r3_pilot/PILOT-REPORT.md` for the
   evidence; if the full run is approved, H4 must either be reported with that caveat or the no-data arm moved
   to a harness where search is off.
6. Gemini model versions at Google rotate; the run records the model string, the agy version and the date for
   every episode, and a mid-run change invalidates the run.

## Pilot (the only thing approved)

2 throwaway hunts, labelled pilot-only and excluded from all results, on testbed Store F (one positive with
gold from `ocsf-semantic-testbed/_work/ground_truth.json`, one null), 2 trials each, evidence plus a no-data
check, at most about 150 `agy` calls, stopping if any quota bucket falls below 50%. Harness in
`r3_harness/`, output in `r3_pilot/`. The pilot hunts are not among the 24 frozen hunts and no prompt text
here is frozen: the pilot may change the harness prompt, and the freeze of `prompts/` happens after it.
