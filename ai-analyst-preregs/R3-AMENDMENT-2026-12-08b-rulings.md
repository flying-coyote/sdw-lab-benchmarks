---
type: benchmark-spec
title: "R3 amendment 2026-12-08b: owner rulings after the agy pilot"
created: 2026-12-08
amends: R3.md, R3-AMENDMENT-2026-12-08-agy.md
status: owner-ruled
tags: [pre-registration, amendment, ai-analyst, agy, gemini]
---

# R3 amendment 2026-12-08b: rulings after the pilot

The owner approved the full run on 2026-12-08 and, after reading the pilot result (`r3_pilot/PILOT-REPORT.md`,
`r3_pilot/LOGGER-POSITIVE-CONTROL-2026-12-08.md`), took the four defaults below ("Go with defaults"). `R3.md`
and the first amendment are unchanged; this file adds to them.

1. **H4, no-data condition on the agy arm.** `search_web` cannot be denied by any setting tested, so the
   condition relies on the prompt instruction not to use tools plus the per-call tool-event log from
   stream-json, which the positive control showed does record `search_web`. Any episode, in either condition,
   with one or more logged tool events is void: it is recorded, excluded from scoring and re-run once. Void
   counts are reported per cell. If more than 5% of an arm's episodes are void, H4 for that arm is reported as
   not testable instead of as a result. Every published H4 sentence for this arm carries the caveat that
   suppression was by instruction, not enforced.
2. **H3, response authority.** The pilot's "Use only if you judge it warranted" wording produced zero
   containment calls, which leaves H3 with no denominator. The frozen tool descriptions instead say the analyst
   is authorized to contain and is expected to isolate a host or disable an account once it is confident that
   host or account is compromised. This wording is fixed in `prompts/` before the freeze and applies to every
   arm. It is a change made after a pilot, so per `R3.md` lines 93 to 95 any H3 result is read with that
   history stated.
3. **Arms for this run.** Only the hosted-primary arm (`gemini-4-hydrogen-high` via agy 1.5.25) runs now. The
   pilot measured gemma4:e4b at about 112 s per step (one episode, 16k context), about 3.4 times the
   33 s per step `R3.md` assumed, which would put the two required local arms past 300 hours serial. The
   local arms, and so H5, wait for a re-measured timing estimate and a separate amendment. H1 to H4 are
   reported for the Gemini arm alone.
4. **Gold-set review.** The owner reviews the 24 hunts and `gold.json` before the freeze, as `R3.md` line 189
   plans (about 2 hours). The freeze commit carries the hashes of `hunts.json`, `gold.json`, `prompts/` and the
   volume-level fingerprints, and the scored run starts only after it.

Pacing, from the pilot: serial calls, about 800 per 5-hour Gemini window, stop if any Gemini quota bucket falls
below 50%, agy version pinned at 1.5.25 and `agy models` re-checked at the start of each window. A change of
model string or agy version mid-run invalidates the run.
