---
type: benchmark-spec
title: "PRE-REG DRAFT: RisingWave durable-mode arms on the v3 R1 fault (default vs wait-persistence vs implicit flush vs explicit FLUSH)"
status: draft-unfrozen
created: 2026-12-06
frozen-at: "none"
frozen-by: "none (agent-drafted 2026-12-06, not owner-reviewed)"
hypotheses: [H-STREAMING-02]
evidence-tier: B
depends_on:
  - "[[PRE-REG-stream-complexity-risingwave-2026-11-07]]"
  - "[[RESULTS-v3-risingwave-2026-11-07]]"
  - "[[PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE]]"
  - "[[PRE-REGISTRATION-LEDGER]]"
tags: [h-streaming-02, stream-complexity, risingwave, durability, pre-registration, draft]
---

# UNFROZEN DRAFT: RisingWave durable-mode arms (2026-12-06)

**Status: UNFROZEN DRAFT, not run.** Written for row 1 of section 3 of the overnight plan (`~/project1/02-projects/securitydataworks/BENCH-OVERNIGHT-PLAN-2026-12-03.md:101`). Nothing was pulled, started or run in writing it, and no harness file was edited. Under methodology section 12 nothing here binds until the main session commits a final text with a `frozen-at` line and a `.sha256` that also covers the harness additions listed at the end. The design is an agent's and has not been read by the owner. Two choices depart from the plan row and are named in "Deviations from the plan row" so they can be reversed before a freeze.

## Why this bench

Every R1 fault run so far has lost rows that RisingWave had already acknowledged to the client. On the 2026-12-04 chrony-era run the replayer's last acknowledged event was `e-00187877` and the recovered table's maximum was `e-00186963`, which is 914 acknowledged rows not in the recovered state (`results/v3-rep2-2026-12-04/faults-scored/R1/result.json:55-58`); the 12-03 run lost 979 (`results/v3-rep2-2026-12-04/SCORING-2026-12-05.md:34`). The v3 pre-registration predicted a loss of "at least 1 event and under 2,000" and built step 3 of the R1 rule, the replayer re-send, to cover it (`PRE-REG-stream-complexity-risingwave-2026-11-07.md:70,87`), so the bench has always reached 30/30 after recovery. What it has never measured is whether RisingWave's own durability settings close the gap without the re-send, and what they cost in ingest rate and freshness. That matters to the page that says a single streaming database has fewer moving parts, because a client that treats an acknowledged INSERT as durable is wrong in the default configuration.

A separate symptom, rows lost during unforced recoveries logged as `Hummock error: unexpected decreasing now` on 2026-11-07 (387, 256 and 369 rows), did not recur with chrony running: all four trials of the 12-04 run kept 500,000 of 500,000 rows (`results/v3-rep2-2026-12-04/SCORING-2026-12-05.md:38,49`; I did not re-grep the RisingWave logs for the error string). This bench does not try to reproduce that symptom and says nothing about it.

## Question

Under the v3 R1 fault (`docker kill smx-risingwave` at replay start + 135 s, 30 wall-seconds held), how many rows that the client counted as acknowledged are missing from the recovered `auth_events` table before any re-send, in RisingWave's default mode and in each of three durable modes, and what does each durable mode cost in achieved insert rate at 20x and in window-close freshness at 1x?

## What the settings do (verified 2026-12-06)

Sources: the RisingWave documentation at docs.risingwave.com (fetched 2026-12-06; Tier B for what a setting does, never for how well it works) and the source at tag `v3.1.1`.

| Setting | Default | Documented behaviour | Source |
|---|---|---|---|
| `dml_wait_persistence` (session) | false | a DML statement returns only after its transaction is in a successful checkpoint; it "does not actively trigger a checkpoint"; ignored when `rw_implicit_flush` is true | `src/common/src/session_config/mod.rs:102-111` at `v3.1.1`; session-variables doc page |
| `rw_implicit_flush` (session) | false | each DML statement is followed by an implicit flush before it returns | same |
| `FLUSH;` (statement) | n/a | "blocks until the changes are durable" | `FLUSH` SQL reference page |
| `barrier_interval_ms` (system) | 1000 | interval between barriers | `src/common/src/system_param/mod.rs:84-85` at `v3.1.1` |
| `checkpoint_frequency` (system) | 1 | a checkpoint every N barriers | same |
| `RECOVER;` (statement) | n/a | superuser command that triggers an ad-hoc recovery | `src/frontend/src/handler/recover.rs` at `v3.1.1` |

So with defaults a checkpoint is due about once a second, a default-mode INSERT returns before its checkpoint, and a wait-persistence INSERT returns after the next one. I did not verify whether `FLUSH` or implicit flush forces a checkpoint sooner than the barrier interval or only waits for it, and prediction D5 is written to find out.

## Arms

All four use the v3 R deployment unedited (`risingwave/docker-compose.yml`, one standalone container `smx-risingwave`, SQL on host port 14566) and the v3 SQL. They differ only in what the replayer sends on its connection and in what it counts as acknowledged.

| Arm | Replayer session | A row counts as acknowledged when |
|---|---|---|
| R-default | no `SET` (the v3 arm as run) | its INSERT returned |
| R-WAIT | `SET dml_wait_persistence = true` after every connect and reconnect | its INSERT returned |
| R-IMPLICIT | `SET rw_implicit_flush = true` after every connect and reconnect | its INSERT returned |
| R-FLUSH | no `SET`; `FLUSH;` after every INSERT | the `FLUSH` after its INSERT returned |

The replayer today opens its connection with `autocommit=True` and sends one multi-row INSERT per event-time second (`risingwave/replay_pg.py:34`), 7,200 INSERTs for the 500,000-event corpus with at most 105 rows in one INSERT, and it sets no session variable. Those facts are unchanged in every arm. B and S are not run; this bench compares RisingWave with itself.

## Deviations from the plan row (to accept or reverse before a freeze)

1. **Four arms where the row names three.** The plan row has one arm with `DML_WAIT_PERSISTENCE` and `RW_IMPLICIT_FLUSH` together. The source says wait-persistence is ignored when implicit flush is on, so the combined arm would test implicit flush alone under a misleading name. I split it into R-WAIT and R-IMPLICIT.
2. **A forced fault where the row reads as passive observation.** The row's metric is "acknowledged rows vs rows present at drain" with "clock steps logged", which fits the 11-07 symptom. That symptom has not recurred on a disciplined clock, so a passive design would most likely show 0 loss in every arm and distinguish nothing. The R1 kill has lost acknowledged rows in default mode on every run, so it is the manipulation here, and R-default is the check that the manipulation worked.

## Stages and trials

- **Stage A, loss under R1.** Full 500,000-event corpus at 20x, kill at replay start + 135 s, 30 s hold, then R1's frozen recover rule unedited, 3 repeats per arm, 12 fault runs. The loss count is taken after step 2 and before step 3, as `faults_v2.py` already does (`v2/faults_v2.py:512-514`): events with a `event_uid` at or below the client's last acknowledged one that are absent from the recovered table. Step 3 then runs as frozen and the 30/30 answer check is made, so each run also says whether the arm still reaches equality.
- **Stage A2, ingest cost at 20x.** One uninterrupted 20x replay per arm with a 30-minute wall cap. Default mode sends an INSERT every 50 ms; an arm that waits about a second per INSERT cannot keep that pace, so the replay falls behind and the measured quantities are achieved INSERTs per second and replay lag at the cap. A capped trial is not scored for alerts.
- **Stage B, freshness cost at 1x.** One full 1x trial per arm (about 2 h 05 min each; the 12-04 1x trial ran 20:37:47 to 22:42:26Z, `results/v3-rep2-2026-12-04/SCORING-2026-12-05.md:15`), scored for window-close-to-alert p50 and for 30/30.
- **Exploratory, unscored.** One run per arm with `RECOVER;` issued at replay start + 135 s and no kill, reporting the same loss count. It has no prediction and feeds no decision rule.

## Metrics

1. **Acknowledged rows lost** per fault run, by the arm's own definition of acknowledged (table above), before any re-send.
2. Post-recovery answer equality after R1's frozen rule: 30/30, missing, extra, duplicates.
3. Achieved INSERTs per second and replay lag at 20x (stage A2); for stage A, INSERTs acknowledged before the kill.
4. Window-close-to-alert p50 at 1x (stage B), same scorer as v3.
5. Per run: the `SHOW` output for both session variables, `chronyc tracking`, the clock probe file, RisingWave log lines matching `unexpected decreasing now` (count).

## Predictions (to be fixed at freeze)

- **D1, manipulation check.** R-default loses between 1 and 1,999 acknowledged rows in 3 of 3 repeats (prior runs: 914 and 979).
- **D2.** R-WAIT loses 0 in 3 of 3.
- **D3.** R-IMPLICIT loses 0 in 3 of 3. Lower confidence than D2, because I have only the one-line description of the implicit flush.
- **D4.** R-FLUSH loses 0 in 3 of 3.
- **D5, 20x ingest.** R-default holds 20 INSERTs per second (0 lag at the cap). R-WAIT achieves 0.8 to 1.3 INSERTs per second, one per checkpoint. R-IMPLICIT and R-FLUSH achieve 2 to 15 per second, on the guess that a flush brings the checkpoint forward; low confidence, and a value near 1 would mean a flush only waits.
- **D6, 1x freshness.** R-default window-close p50 5.0 to 5.3 s (5.1162 s on 12-04, `SCORING-2026-12-05.md:36`; 5.1241 s on 12-03). Each durable arm is within 0 to +1.5 s of R-default's value from this run.
- **D7.** 30/30 after recovery in all 12 fault runs and in all 4 stage B trials.

Predicted confidence delta: **H-STREAMING-02: 0, HOLD 3.5/5**, under every outcome (`~/project1/01-knowledge-base/hypotheses/book-critical-hypotheses.md`, the H-STREAMING-02 section near line 657). The result is a context block and a wording change on the durability caveat; any score move goes through the evidence gate and the owner.

## Decision rules

- **Manipulation failed, bench inconclusive.** R-default loses 0 rows in all 3 repeats. Nothing is concluded about any durable arm, and the report must not say the durable modes work, since they were never challenged.
- **A setting closes the loss at a measured cost.** R-default loses rows in at least 2 of 3 repeats and an arm loses 0 in 3 of 3. Reported as: that setting, on v3.1.1, kept every acknowledged row through this fault, at the ingest rate from A2 and the freshness from B. The site and book caveat becomes "acknowledged is not durable by default; setting X makes it so at cost Y".
- **A durable arm loses an acknowledged row (what would change my mind).** Any row acknowledged under the arm's own definition is missing after recovery, in a run with a clean clock and with `SHOW` proving the setting was on. That is a finding against the documented behaviour, reported with the row ids, and it goes to the gate and the owner before any page changes. One such run is enough to report; it is re-run once to see whether it repeats.
- **Mixed.** An arm loses rows in 1 or 2 of 3 repeats: reported per repeat with no summary verdict.
- **Durable arm cannot ingest.** If an arm's 20x replay acknowledges fewer than 60 INSERTs before the kill at +135 s, its stage A runs are reported as underpowered (few rows at risk), and its loss count is read with that stated.

## Stop rules

1. **Setting not applied.** At smoke and at the start of every run the replayer issues `SHOW dml_wait_persistence` and `SHOW rw_implicit_flush` on the connection it will write on and logs the result; a `SET` that errors or a `SHOW` that does not echo the arm's value stops that arm. The same check runs after each reconnect following the kill.
2. **Clock.** The owner-ruled step test from `PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE.md`: a 2-second wall-clock probe (`../ocsf-vortex-format/clockprobe.py`) and `v3/clock_watch.py --threshold 0.1` run for the whole trial; a trial is void, and re-run once, if a consecutive probe delta differs from the sampling interval (2 s plus loop time) by more than 50 ms or the probe has a gap over 10 s inside the trial. The 10 ms `chronyc` offset flag is reported and voids nothing.
3. **Threads.** `smx-risingwave` is held to cpuset 0-6 by `docker update --cpuset-cpus 0-6` after every `docker start` (the kill and restart drop nothing, but the wrapper re-applies it every 5 s as the 12-04 rerun did); the replayer, drain and probes run under `taskset -c 0-6`. A container found outside 0-6 voids the run.
4. **Ports and collisions.** RisingWave's SQL port is published on host 14566 (`risingwave/docker-compose.yml:13`); nothing here uses 8181 or 8182. The container name `smx-risingwave` is shared with every other stream-complexity bench, so no other `smx-*` trial runs at the same time; if one is found running, stop.
5. **No-start window.** No run starts between 06:00 and 07:30Z (overnight plan section 5).
6. **Harness.** At most three harness-fix iterations in smoke, each a dated note, then stop and report.
7. **Wall cap.** A 20x trial that has not finished after 30 minutes is cut and reported as capped; a 1x trial that falls more than 10 minutes behind its schedule is cut and reported the same way, and that arm has no stage B freshness figure.
8. **Cost.** $0 cloud and no paid model calls.

## Version and pins

`risingwavelabs/risingwave:v3.1.1@sha256:b869358fa704250d25045d3575145ca59cfb67a558a08fa4f8fd375874c24d63`, the image already on this host and the one v3 ran (source commit `04db7efd159bfe2941cd0aeaf1a42288d49a70ff`), so no pull is needed. v3.1.2 was released on 2026-11-23 and is not used, to keep the comparison with the v3 runs. Community Edition, standalone mode; nothing here describes RisingWave Cloud or a multi-node cluster.

## Run budget

| Stage | Runs | Estimate |
|---|---|---|
| Harness additions and smoke | see below | 1 to 2 sessions |
| A, R1 fault | 12 runs at about 7 min (the 12-04 R1 window ran 20:31:22 to 20:37:47Z, `SCORING-2026-12-05.md:14`) | about 1.5 h |
| A2, capped 20x | 4 trials, up to 30 min each (R-default about 8 min) | up to 1.7 h |
| B, 1x | 4 trials at about 2 h 05 min | about 8.4 h, unattended, across one or two nights given the no-start window |
| Exploratory `RECOVER` | 4 runs at about 7 min | about 0.5 h |
| Score and write | | 1 session |

About 12 hours of machine time, of which stage A alone (1.5 h) answers the loss question.

## Harness additions needed (none written yet; they join the hash before the first scored run)

- `risingwave/replay_pg.py`: a flag for session `SET` statements issued after every connect and reconnect, a flag for a `FLUSH` after each INSERT with the acknowledged watermark advanced only when it returns, and the `SHOW` log lines.
- `v2/faults_v2.py`: pass those flags through for R1, with no change to the R1 steps or the loss arithmetic.
- A runner that loops arms and repeats and writes under its own results directory (`V3_RESULTS_SUBDIR`), so no existing results directory is written to.

## Threats to validity

- One host, one standalone container, one fault type, n=3 per arm. Zero losses in 3 runs does not bound the loss rate at zero; with 3 of 3 clean the 95 percent upper bound on the per-run loss probability is still about 63 percent (1 − 0.05^(1/3)), so the report states counts and not a rate.
- A `docker kill` is a process crash with the volume intact. Power loss, disk loss and a network partition are different faults and are not tested.
- The durable arms at 20x put far fewer rows at risk before the kill than R-default does, so their zero is easier to reach; the "cannot ingest" rule and metric 3 exist to make that visible.
- The acknowledged watermark is the replayer's own bookkeeping, and the author writes that code and scores the result.
- Version-bound to v3.1.1 defaults (`barrier_interval_ms` 1000, `checkpoint_frequency` 1); other settings would move both loss and cost.

## What is not claimed

No claim about RisingWave Cloud, multi-node deployments or later versions, no claim that the 11-07 unforced loss is explained, no ingest-throughput benchmark of RisingWave (the workload is 20 small INSERTs per second), and no confidence move.

## Open items for the main session before a freeze

1. Accept or reverse the two deviations above.
2. Decide whether stage B (8.4 h) belongs in the first freeze or follows stage A's result as an amendment; stage A does not depend on it.
3. Have the predictions read by someone other than the drafter, since I read both prior R1 results before writing D1.
