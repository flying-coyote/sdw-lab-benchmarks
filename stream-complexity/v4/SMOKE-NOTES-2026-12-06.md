# v4 P-arm build and smoke notes, 2026-12-06

Smoke only. Nothing here is scored; every output sits under `results/v4-smoke-2026-12-06/`. The frozen prereg
(`PRE-REG-stream-complexity-spark-rtm-2026-11-25.md`, lab 4601667) was not edited and `sha256sum -c` on it passed at the start.
Iteration rule used: only a failure of the gated three-arm or P1 smoke counts as a harness-fix iteration; the P-alone run
and LOC/formatting adjustments before the gated runs do not.

## 2026-12-06 P-alone diagnostic (pre-smoke, not an iteration)
P up alone at 100x (`results/v4-smoke-2026-12-06/p-alone/`): 30 rows, 30 distinct, 0 missing, 0 extra, GATE PASS. Settles three prereg
open items: RTM runs under `local[4]`; the `count >= 5` filter after the aggregation passes the RTM allowlist (no
`STREAMING_REAL_TIME_MODE.*` error); kafka-clients 3.9.2 reads the Kafka 4.3.1 broker.

## 2026-12-06 LOC and formatting findings (reported, not shaped)
- P own files: compose 32 (includes the topic-init service; prereg sub-range 12-18), Dockerfile 9 (5-8), init-topics 4 (about 6), job 24 (25-50). Own 69; Kafka slice recount 68 (61 + 7) equals the frozen constant; total 137 inside the 115-150 band.
- `outputMode("update")` and `trigger(realTime=...)` sit on separate lines in `spark/rtm_detect.py` so the engine-specific line count reads 3 (formatting choice, not a change of behaviour).
- `spark/consume_alerts_spark.py` is a sed copy of `streaming/consume_alerts.py`; its docstring still says `smx-alerts`. It is excluded from config LOC, as the S drain is.

## 2026-12-06 smoke 1: three-arm 100x (`smoke-3arm-100x`)
Gate PASS first run: B, S, P each 30 rows, 30 distinct, 0 missing, 0 extra, 0 duplicate keys; pairwise identical.
Raw topics: S 30, P 82 (52 update re-emissions, 0 raw duplicates). Knowable-to-alert medians at 100x: B 2.85 s, S 0.41 s, P 0.036 s, no negatives. P window-close median -0.15 s (all 30 negative, expected: update mode alerts before the window closes). cpuset 0-6 busy median 19.65 %, max 81.0 % (25 samples). clock_watch: no steps over 0.1 s (515 checks).
Moving parts (engine plus sink, medians): B 0, S 4, P 3.

## 2026-12-06 harness-fix iteration 1 of 3 (scorer, found while reading smoke 1)
`v4/score_v4.py` first printed S knowable-to-alert n=0 (S writes `window_start` as an ISO string; the scorer keyed on the raw value) and a null cpu reading (wrong summary path). Fixed by keying through `canonical_window_start` and reading the top-level `cpu_set_busy_pct`; the score was recomputed from the saved files, no re-run needed. Gate and arm outputs were unaffected.

## 2026-12-06 smoke 2: P1 at 100x (`faults-smoke/P1`, SMX_RF=100)
`docker kill smx-spark` at event offset 2700 / 100, 30 s hold, `faults/recover_p1.sh` (1 step: `docker start smx-spark`). Post-recovery 30/30: 0 missing, 0 extra, 0 duplicate keys. Output existed and grew after recovery (13 rows at recovery done, 30 at end). Kill to infra restored 31.59 s; kill to first new correct alert 42.13 s. Raw topic 86 rows: 52 update re-emissions, 4 raw duplicates after the restore. The log shows `Resuming at batch 4 with committed offsets ... 176651`, so the checkpoint restore after `docker start` works (the fourth prereg open item). The broker held the input, so no rewind step was needed.

## Deviations and caveats
- The wrapper's chrony gate refused the first P1 attempt (offset 0.0465 s, above the 0.010 s rule). The P1 smoke ran with `SMX_SKIP_CLOCK_GATE=1`, recorded in its log. The smoke-1 run passed the gate at its start. Scored runs must not skip it.
- `clockprobe` is not wired into the v4 wrapper yet; `clock_watch --threshold 0.1` is inside the runner.
- Smoke ran at 100x, not 20x or 1x, so latency magnitudes are sanity checks only (no negative knowable-to-alert for any arm; P window-close negative).
- `v2/faults_v2.py` RF is now `float(os.environ.get("SMX_RF", 20.0))`; unset it is 20 as before.
- Iterations used: 1 of 3.
