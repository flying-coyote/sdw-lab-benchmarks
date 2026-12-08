# run_r3.py dry run, stub backend (2026-12-08, no agy LLM calls)

Manifest: `run_manifest.json` (72 cells, 576 episodes, seed 20261208). Stub replies: one query then an answer for
evidence episodes, one answer for no-data. Version, `agy models` line, binary sha and quota come from files in
`<out>/_stub/` that the test edits while the driver runs. Stub episode files keep the `agy__` prefix.

| Test | Setup | Result |
| --- | --- | --- |
| Order | `--order-only`, run twice | 576 lines, identical md5 both times; trial-outer (72 cells per trial, trials 1 to 8); `expected_order.txt` |
| Run order equals schedule | full run in `runA` over three invocations | the finished-episode order in `run.log` equals `expected_order.txt` exactly; 578 log lines, 576 unique episodes, 0 duplicates |
| Resume after clean stop | `--max-episodes 40`, then SIGTERM after about 6 s, then restart | exit 0 each time; the restart continued at the next unfinished cell; `state.json` and the episode files agree (reconcile found nothing missing) |
| Void, re-run once | T-P8 4x evidence trial 1 voids on attempt 1; T-P8 16x evidence trial 1 voids on both | 3 `VOID_*` files; the first case finished on attempt 2 and was scored; the second ended `void_final`, never scored; final tally 575 done, 1 void_final |
| Pacing | restart with `--window-calls 60 --window-seconds 4` | 110 PACE sleep events, run completed 576 of 576; the window count never exceeded 60 minus the reservation |
| Quota stop mid-run | `quota.json` set to gemini-5h 0.42 while running | exit 3 at the next check (after 25 episodes), reason names the bucket; restart with the quota restored resumed at episode 26 |
| Quota unreadable | `quota.json` set to `{}` | exit 3, "quota unreadable twice" |
| Version abort | `version.txt` set to 1.5.27 mid-run | exit 4 before the next episode; 17 episodes done, none run on the changed version |
| Models line abort | `models.txt` changed to "(Medium)" | exit 4 at the restart check |
| Infra failure | two first episodes with every call failing | two `INFRA_*` files, exit 5, not scored |
| STOP file | `STOP` present in the out dir | exit 0 before any episode |
| Single instance | second driver on a live out dir | "another run_r3.py holds the lock", exit 6 |
| Real environment pieces (not stub) | `RealEnv` version, models line, binary sha, quota, chrony | 1.5.26, matching models line, sha e3750a6a..., quota 0.9088 / 0.9514 / 0.7198 / 1, chrony readable |

One defect was found and fixed during the dry run: the start-of-process check ran outside the stop handler, so a bad
quota or version at launch ended in a traceback with exit 1 instead of the intended exit 3 or 4. It is inside the
handler now, and the two launch-time cases above were re-run after the fix. The hashes in the draft were taken
after that fix.
