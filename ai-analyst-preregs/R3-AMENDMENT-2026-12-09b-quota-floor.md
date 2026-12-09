# R3 amendment, 2026-12-09b: lower the quota stop floor from 0.50 to 0.20

Owner ruling 2026-12-09 (local), chosen from three options offered (0.20 to finish, 0.40 for partial progress, keep 0.50 and wait).

## What happened

The run stopped with exit 3 at 2026-12-09T12:39:06-0500: `Gemini bucket below 0.5: {"gemini-weekly": 0.4956}`. At the stop 357 of 576 episodes were complete, with no tool-event voids and no infrastructure failures since the restore amendment (`R3-AMENDMENT-2026-12-09-agy-restore.md`). The weekly bucket refilled slowly afterwards (0.4983 at 14:40).

From the driver's CHECK lines, each 25-episode block used about 0.03 of the weekly bucket, so the remaining 219 episodes need about 0.26 and the run should finish with the bucket near 0.24.

## Change

`r3_harness/run_r3.py`: the quota floor is 0.20 instead of 0.50, in the docstring, the `--quota-floor` default and the guard that refuses overrides outside `--stub`. The floor still applies to every Gemini bucket (weekly and 5-hour). Nothing else in the file changed.

- sha256 before (frozen in `R3-AMENDMENT-2026-12-08c-freeze.md`): `233e57c754462af0e5b9bcfc55801704bc04d06a920e9dc95df84c64244a136c`
- sha256 after: `acea1d0654a9c636226b6f9a298c1cd408b4e62a5af7a7de3e7c84759e47405b`

## Not changed

The manifest, hunts, gold, prompts, volume levels, seed, cell order, the 800-calls-per-5-hour pacing, the void rules, the version and binary pin, and the H1 to H4 analysis plan. The manifest hash in `state.json` is unchanged, so the run resumes from its own state with the same command.

## Why this does not touch the measurement

The floor only decides when the driver pauses between episodes. It has no effect on what an episode sends or how it is scored. Pacing is unchanged, so the call rate inside a window is the same as before.

## Disclosure for RESULTS

RESULTS will report this stop and the floor change. The Gemini app appears to draw on a separate quota from agy: a Deep Research run (13:33 to 14:12) and a Carbon thread (14:13 to 14:24) left the agy weekly bucket flat at 30-minute resolution. So the lower floor mainly limits other agy CLI use this week.
