---
type: benchmark-preregistration
title: "stream-complexity v3: chrony-clean replication addendum (2026-12-03)"
created: 2026-12-03
status: frozen by agent, not owner-reviewed; prepared, NOT run
parent: PRE-REG-stream-complexity-risingwave-2026-11-07.md (frozen at lab commit dbf7406), unchanged
hypotheses: [H-STREAMING-02]
---

# Replication addendum: chrony-clean rerun of the v3 chain (2026-12-03)

Frozen before any 2026-12-03 trial. The 2026-11-07 v3 run was pre-chrony (the WSL2 clock fix landed 11-07 and the
R1 smoke that day saw `Hummock error: unexpected decreasing now`, `v3/clock_watch.py:5`), and the runner says "No
re-runs" (`v3/run_scored_v3.sh:3`), so this is a new dated results directory, not a re-run of the old one. Not blind:
I have read the 11-07 RESULTS.

## What is unchanged

Arms (B, S, R at the pinned images), the detection, the corpus, metrics, answer-equality gate, fault R1 and its
rewind rule, every threshold, every prediction and every decision rule are exactly those in the frozen prereg. The
chain is `v3/run_scored_v3.sh` as frozen: three 20x trials, R1 on the full corpus at 20x, then the 1x trial, and
whatever each step produces is the scored result. RisingWave durable-mode (`DML_WAIT_PERSISTENCE`,
`RW_IMPLICIT_FLUSH`, explicit `FLUSH`) is **not in this run**; it is a separate arm with no prereg or harness.

## What changes

1. **Output directory only.** Runners read `V3_RESULTS_SUBDIR` (default `v3`, so old behaviour is unchanged); this run
   uses `results/v3-rep-2026-12-03/`. Diff: `run_scored_v3.sh` and `run_trial_v3.sh` swap the literal `results/v3` for
   the variable, and the trial runner copies `edition-probe-risingwave.json` to `results/` only when the subdir is
   `v3`, so the 11-07 evidence file is not overwritten.
2. **Clock gate.** Before start, `chronyc tracking` "System time" must read under 10 ms; the wrapper refuses to start
   otherwise. On 2026-12-04 00:51Z it read `System time : 0.000018229 seconds fast of NTP time`, `RMS offset
   0.000043746 seconds` (the plan's 0.5515 s reading is stale). `chronyc tracking` is logged at start, hourly and at
   end to `chrony.log` in the results dir. A trial that overlaps an hourly reading of 10 ms or more, or a wall-clock
   step flagged by `clock_watch.py` (0.2 s threshold, as frozen), is void and reported as void, not re-run.
3. **Seven-thread cap, disclosed.** `docker update --cpuset-cpus 0-6` on every `smx-*` container and
   `taskset -c 0-6` on the host harness. Because `run_trial_v3.sh` recreates the stack per trial, the wrapper
   re-applies the cpuset every 5 s, so the cap lands within about 5 s of bring-up and not at the instant of start
   (applications logged to `cpuset.log`). The 11-07 run was uncapped on 14 processors, so this is a **condition
   difference**: R's 1x and 20x freshness are not like-for-like with 11-07, and the cap is kept out of the scored
   compose files so config LOC is unaffected. Untested: whether the cpuset persists across the R1 `docker kill` /
   `docker start` (it should, since it is container config).
4. **Host gates.** The wrapper refuses to start with `MemAvailable` under 20 GB. Quiet-box conditions (no model
   server, no second session's workers) are asked of the operator, not enforced.

## Predictions (copied verbatim from the frozen prereg, `PRE-REG-stream-complexity-risingwave-2026-11-07.md`)

- `:83` P1 moving parts. R runs **1 container**, **1 engine-only unit** and **2 engine + sink units**, with **1 to 4 processes** inside the container. R's image is at least 2.5 GB on the `.Size` basis, so R is, like F, light on containers and heavy on footprint.
- `:84` P2 config surface. R lands at **35 to 80 LOC**, below B's 131 and S's 197.
- `:85-89` P3 recovery. R1: **3 steps**, kill → first new correct alert **under 60 s** (including the 30 s hold), post-recovery **30/30 with 0 missing, 0 extra and 0 duplicates in the file**, and raw engine duplicates **0 to 1**. Checkpoint loss on R1: **at least 1 event and under 2,000** (about 1 s of events at 20× plus in-flight batches), which is what makes step 3 necessary. The structural prediction: R1 needs **more steps than S2 (2) and fewer than F1 (4)**. R2: dropped as identical to R1.
- `:90` P4 freshness. At 20×: R p50 **0.3 to 2.0 s**. At 1×: R p50 **2.0 to 3.5 s**, against v2's S at about 2.2 s.
- `:91` P5 equality. 30/30, pairwise identical across B, S and R, on all three 20× trials and the 1× trial.
- `:92` P6 platform dependence. R scores **1**, with **0** paid-gated features needed for recovery parity; engine-specific SQL lines R ≥ 2.
- `:93` H-STREAMING-02's own number. Config LOC cut **59 to 82%**, engine + sink units **50%**.

11-07 outcome for reference (RESULTS-v3 `:142`): P4 20x MISS at 3.254 s pooled. Whether the 3.25 s was a clock-step
effect or intrinsic is the question this run bears on; the replication does not change the prediction.

## What would change my mind (from the plan, job 2)

R loses acknowledged rows (input-check missing uids, R1 checkpoint loss outside prediction aside) with the offset under
10 ms throughout, or the 1x p50 ordering (R 5.44 s, S 2.17 s; RESULTS-v3 `:13,105`) flips. Anything else after seeing
data is labelled post-hoc.

## Outputs

`results/v3-rep-2026-12-03/` (trial dirs, `scored-status.txt`, `chrony.log`, `cpuset.log`, `overnight.log`), then a new
RESULTS file. `v3/score_v3.py` hardcodes `results/v3` (`:10`) and must be pointed at the new dir before scoring.
Entry point: `v3/run_overnight_2026-12-03.sh`.
