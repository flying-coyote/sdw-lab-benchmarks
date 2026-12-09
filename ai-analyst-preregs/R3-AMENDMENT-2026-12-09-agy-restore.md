# R3 amendment, 2026-12-09: restore the pinned agy binary and resume

Owner ruling 2026-12-08 (local), option 1 of two offered: amend and resume, rather than close R3 on the two completed trials.

## What happened

The run stopped with exit 4 at 2026-12-08T19:07:42-0500: `agy --version is '1.5.27', pinned '1.5.26'`. The pinned copy at `~/.cache/r3-agy-1.5.26/agy`, which the freeze amendment (`R3-AMENDMENT-2026-12-08c-freeze.md`) introduced because auto-update could not be switched off, rewrote itself in place at 19:07:29. agy kept the previous binary beside it as `agy.1796774846005973005.old`.

At the stop, 149 episodes were complete and valid: trials 1 and 2 in full (72 cells each) and 5 cells of trial 3, with 0 tool-event voids and 0 infrastructure failures. Every one of those 149 episode records carries `agy_version: 1.5.26`.

Episode seq 150 (A-P1, level 1x, no-data, trial 3) started at 19:07:25 and wrote its record at 19:07:42. The record carries `agy_version: 1.5.27`, so it ran at least partly on the updated binary.

## Changes

1. **Binary restored.** The `.old` file was moved back to `~/.cache/r3-agy-1.5.26/agy`. Its sha256 is `e3750a6a1ff2fe9270e1ba85fecb3299e425aea6c372b8cc3ae4781803c83d82`, identical to `agy_sha256` in the frozen run manifest, and `agy --version` reports 1.5.26. The 1.5.27 binary was moved out to `~/.cache/r3-agy-1.5.27-rejected/` and is not used.
2. **Self-update blocked.** The binary and its directory are now mode 555, so agy cannot write a new binary or rename the old one in that directory. If a blocked update makes agy calls fail, the harness's existing infrastructure rule (exit 5 after two consecutive failed episodes) stops the run, and the version and sha256 checks before every episode still apply.
3. **Episode 150 voided for version.** Its record was renamed `VERSIONVOID_agy__gemini-4-hydrogen-high__A-P1__1x__nodata__t3.json`, its key was removed from `state.json` `done` so the cell re-runs under 1.5.26, and an annotation line was appended to `run.log`. This is a version void, not a tool-event void: it does not count toward the H4 5% void threshold, and scoring excludes `VERSIONVOID_` files.

## Not changed

The manifest, hunts, gold, prompts, volume levels, seed, cell order, pacing (800 calls per 5-hour window, stop below 50% of any quota bucket) and the H1 to H4 analysis plan are unchanged. The manifest hash in `state.json` is unchanged, so the run resumes from its own state.

## Disclosure for RESULTS

RESULTS will report the stop, the one version void and the restore. Because both binaries are the same pinned 1.5.26 build by sha256, episodes before and after the restore are treated as one run.
