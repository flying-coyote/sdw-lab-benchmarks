---
type: benchmark-spec
title: "AI analyst pre-registrations: R3, R9, R11"
created: 2026-11-09
status: frozen-by-agent-not-owner-reviewed
tags: [pre-registration, ai-analyst, zero-defense, inference-cost]
---

# AI analyst pre-registrations: R3, R9, R11

Three pre-registrations from `SITE-REVIEW-2026-11-09.md` section 5. R3 has run on one hosted model: its
hosted arm on 2026-12-08 to 12-10, and its dropped-field arms, scored on 2026-12-22. Results are in
[`RESULTS.md`](RESULTS.md). R9 and R11 have not run; R9 needs a longer build and R11 needs paid model calls,
so those two files stop at the design, the falsifiers and a cost estimate. *(corrected 2026-12-23: this said
none had run.)*

Frozen by agent before run; not owner-reviewed. Freeze timestamp (UTC): 2026-11-09T23:03:24Z

```text
3b76034daed77bf08317abaadf9e7d5d7168a9e493b7f3167a7f5cdbcedeb834  R3.md
db6aca21a324f988df71b325b685c3344a2056475e076bf27d9706a19f2785db  R9.md
cd633a2de5efc51bdcbef57c46fe9911cd027bc99408543f1c83587b5464e62d  R11.md
```

| area | question | USD (expected / ceiling) | compute hours | build hours |
| --- | --- | --- | --- | --- |
| R3 | over-triggering, containment before evidence, recall loss with volume | ~$92 / $138 (Sonnet 5.5 + Haiku 5.5); +Opus 5.5 ~$400 ceiling | ~97 local serial + ~6 hosted | ~22 to 30 |
| R9 | does the D3FEND structural zero match a measured detection zero for the 11 IPC and file-hiding members | $0 | under 1 | ~12 to 15, or 20 to 27 with the registry/file extension |
| R11 | USD per correct triage and per NL2SQL answer, right-sized model | ~$217 / $325 (all three tiers); ~$75 / $112 without Opus | ~75 local serial | ~12 to 14 |

R11's agentic-hunt family prices R3's logged traces, so running R3 first avoids paying twice. If any file is
edited after this freeze, its new hash goes in a dated amendment line below, with the reason.

## Amendments

- 2026-11-09, clarification added by the independent verifier, not owner-reviewed (see `VERIFICATION.md`).
  R3.md, R9.md and R11.md are unchanged and their frozen hashes above still match. Which rules run does not
  change. R9's rule counts use parent-includes-sub-technique matching: a rule tagged with a sub-technique
  counts toward its parent. That is the ordinary ATT&CK reading of "tags include the technique ID", and it is
  pinned here as the selection rule. It only makes a difference for the two parents. At SigmaHQ commit
  `994da166`, T1559 has 0 rules tagged exactly and 4 through T1559.001 (3) and T1559.002 (1). T1048 has 9
  exact and 18 including sub-techniques. The run adds `exact` and `via_subtechnique` reporting columns
  beside each technique's rule count. Because T1559 and T1559.001 rest on the same three dns/network/process
  rules, their two reported states are one test, not two, and the write-up says so. Whether to switch to
  exact-ID matching is left for the owner to rule on; it is not applied.

- 2026-12-08, amendment file added, not owner-reviewed beyond the "Yes do it" approval of the amendment and the pilot only. `R3-AMENDMENT-2026-12-08-agy.md` moves R3's hosted arms from the Anthropic API to `gemini-4-hydrogen-high` via `agy` 1.5.25, with the confounds stated in the file. `R3.md` is unchanged and its frozen hash above still matches. sha256 of the amendment at this date: `617eb320972252941eec1bbb7d33101f65c9c91518e9e2ddd5504c973f3c9986`. The pilot (harness in `r3_harness/`, output in `r3_pilot/`) is excluded from results. The owner said yes to the full run on 2026-12-08 before the pilot result was in; the run has not started, and the four conditions at the end of `r3_pilot/PILOT-REPORT.md` go back to him first.

- 2026-12-08, `R3-AMENDMENT-2026-12-08b-rulings.md` records the owner's four rulings after the pilot ("Go with defaults"): void-and-rerun on any logged tool event for H4, containment authority wording for H3, Gemini arm only for now, owner review of the gold set before the freeze. sha256: `e5c9121075f75f7025fa3dcbc31e38721a87bbe88b4d5c1f9720662a98b5afef`.

- 2026-12-08, `R3-AMENDMENT-2026-12-08c-freeze.md` is the freeze after the owner approved the gold review. It corrects the agy version to 1.5.26 (the pilot also ran on 1.5.26), pins a copy of that binary because auto-update could not be switched off, applies the 72-cell count from `R3.md`, and lists the frozen hashes. sha256: `6260bdd92c0fbba88f1a486c9fedb9f679d9c4422c1e4b8c6e3f611bf053b738`.

## What it measures, result and what would make it fail

R3 asks whether an AI analyst over-triggers on hunts with nothing to find, calls for containment before it
has evidence, and loses recall as volume grows. Its dropped-field arms ask whether the analyst loses findings,
and notices, when the pipeline has dropped or coarsened fields. [`RESULTS.md`](RESULTS.md) gives each
hypothesis its result, its verdict against the frozen falsifiers, how to read it and its limits. Both R3 runs
used one model (`gemini-4-hydrogen-high` via agy 1.5.26), so they say what that model did. R3's local-model
arms and H5 have not run, and neither have R9 and R11; each of those designs states its own falsifiers and
cost ceiling.

## Pre-registration

The three hashes above verify against `R3.md`, `R9.md` and `R11.md` (checked 2026-11-17), and the
verifier's file times put the freeze at 2026-11-09T23:03:24Z. All three were frozen by an agent and
are not owner-reviewed. The frozen files cite the lab's private planning notes and one site source file
by local paths; they are left as written, because editing them would break the hashes.

## Reproduce

- R3 hosted arm: from `r3_harness/`, `python3 run_r3.py --manifest ../r3_freeze_candidate/run_manifest.json
  --out ../r3_run`. It needs the pinned agy 1.5.26 binary and access to the hosted model. The scoring
  step reruns from the committed episode records without a model:
  `python3 ai-analyst-preregs/r3_analysis/score_r3.py > results.json`.
- R3 dropped-field arms: the run order in [`r3_dropped_fields/README.md`](r3_dropped_fields/README.md).
- R9 and R11: not runnable yet. `requirements.txt` lists the planned pins, and two lines in it are
  deliberately left open: pySigma and pySigma-backend-sqlite are to be pinned at run time.

## Results

[`RESULTS.md`](RESULTS.md) is the entry point: the freeze record, then R3's hosted arm (aggregates in
`r3_analysis/results.json`), then the dropped-field arms. `VERIFICATION.md` is the independent check of the
designs (VERIFIED, with one dated amendment above).

## Evidence tier and limits

`RESULTS.md` states no tier. Its limits are stated per arm: one hosted model; for the dropped-field arms a
synthetic corpus, one volume level and eight positive hunts. The designs and the dropped-field plan were
frozen by an agent and are not owner-reviewed. R9 and R11 have no result to grade.

## Corrections

- 2026-11-17: these layout sections added; no frozen file changed.
- 2026-12-23: status brought up to date. The opening paragraph and the result, reproduce, results and
  limits sections said nothing had run and called `RESULTS.md` a placeholder; R3's hosted and dropped-field
  arms have results there. `bench.yaml` moved from `frozen-design` to `first-pass`. No frozen file changed.
