---
type: benchmark-spec
title: "FREEZE CHECKLIST: stream-complexity v4 (Spark 4.3.0 Real-Time Mode arm), 2026-12-04"
status: draft checklist, agent-written, NOT owner-reviewed; nothing run, pulled or committed
parent: ../PRE-REG-stream-complexity-spark-rtm-2026-11-25.md (unedited by this file)
hypotheses: [H-STREAMING-02, H-IMPL-01]
---

# Freeze checklist, stream-complexity v4 Spark RTM arm (2026-12-04)

This file does not edit the prereg. It lists what must be true, and what must be amended, before the main session commits the prereg as the freeze (methodology section 12), plus a harness plan and an hours estimate. Prereg line numbers refer to `PRE-REG-stream-complexity-spark-rtm-2026-11-25.md`.

## 1. Primary-source check, 2026-12-04

| Claim in prereg | Checked | Result |
|---|---|---|
| Spark 4.3.0 exists, RTM stateful queries supported | https://spark.apache.org/releases/spark-release-4-3-0.html | Page exists; text reads "Real-Time Mode now supports stateful queries: streaming aggregation, ..." and notes a quarterly feature-release cadence. I did not re-verify the 2026-10-30 date the prereg cites. |
| RTM docs: update mode only, min batch duration, `foreachBatch` unsupported, allowlist error | https://spark.apache.org/docs/4.3.0/streaming/real-time-mode.html | Page exists; the update-mode requirement, `spark.sql.streaming.realTimeMode.minBatchDuration`, the `foreachBatch` exclusion and the allowlist error name are all present. The error name there is `STREAMING_REAL_TIME_MODE.OPERATOR_OR_SINK_NOT_IN_ALLOWLIST`, while prereg line (Blocker paragraph) names `STREAMING_REAL_TIME_MODE.SINK_NOT_SUPPORTED`. Reconcile (item A4 below). |
| Image tag | https://hub.docker.com/v2/repositories/apache/spark/tags/4.3.0-scala2.13-java21-python3-ubuntu | Tag exists; `tag_last_pushed` 2026-11-05T23:29:40Z, `full_size` 808,736,627 bytes, amd64 digest prefix `sha256:19e80b60d4f4`, arm64 `sha256:dfcbd334c029`. Matches the prereg. The full amd64 digest is still to be read at pull and pinned. |
| Kafka connector | https://repo1.maven.org/maven2/org/apache/spark/spark-sql-kafka-0-10_2.13/4.3.0/spark-sql-kafka-0-10_2.13-4.3.0.pom | HTTP 200. |
| Iceberg runtime for Spark 4.3 | https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-spark-runtime-4.3_2.13/maven-metadata.xml | Still HTTP 404, as the prereg says; does not bind the design. |

Not verified, and cannot be without running: RTM under `local[N]`, the `count >= 5` filter passing the allowlist, kafka-clients against the Kafka 4.3.1 broker, restore from checkpoint on container restart (all four already carried as open items in the prereg).

## 2. Clock state right now

`chronyc tracking` on 2026-12-04 (read while drafting): `System time : 0.781592965 seconds slow of NTP time`, `RMS offset 0.3966 s`. That fails the 10 ms gate by about 78x. The 12-03 addendum recorded 0.000018 s at 00:51Z, so the clock drifts between sessions (the 12-04 rerun addendum already reports a possible source flip). No v4 timing can start until this reads under 10 ms, and the gate must be a refusal in the wrapper, not an operator check.

## 3. What in the prereg must change before a freeze

Each item is a change to the prereg text or an appendix to it. Since the prereg says post-freeze changes are dated amendments, the cheapest honest route is to make the edits first, then freeze once.

| # | Location | Change | Why |
|---|---|---|---|
| A1 | Header `frozen-at`, `frozen-by`; status paragraph (lines 6 and 20) | Replace the "owed" strings with the freeze commit hash, a real date and the `.sha256` filename, written in the commit that follows the freeze, as the other preregs do. The `.sha256` must cover the prereg, and (per the Status paragraph) gains the harness files before the first scored run. | The ledger requires a stamp; line 6 and 20 are the open items in the plan. |
| A2 | "Hardware and clock" | Add the seven-thread cap from the 12-03 addendum item 3: `docker update --cpuset-cpus 0-6` on every `smx-*` container (re-applied every 5 s) and `taskset -c 0-6` on host processes, disclosed as a condition. State that `spark.master=local[4]` plus Kafka plus Flink plus B share those 7 CPUs, and that the prereg's `local[4]` needs 1 Kafka partition + 2 shuffle partitions = 3 cores minimum, so 4 is fine. | Prereg predates the cap; v4 B and S arms must run under the same condition as the v3 replication or the comparison is cross-condition. |
| A3 | Stop rule 1 and "Hardware and clock" | Align clock rules with the addenda: gate `System time` under 10 ms at start and every 5 minutes (12-04 addendum), a trial overlapping a reading of 10 ms or more is void; `clock_watch.py` step threshold is 0.2 s in the shipped script (default `--threshold 0.2`) while the prereg says 100 ms. Either pass `--threshold 0.1` or amend the prereg to 0.2 s; I recommend passing 0.1 (stricter, prereg stands, no behavior change to v3). | Prereg text and script disagree. |
| A4 | Blocker paragraph, stop rule 2 | Replace the cited sink error `STREAMING_REAL_TIME_MODE.SINK_NOT_SUPPORTED` with what the 4.3.0 docs print, `STREAMING_REAL_TIME_MODE.OPERATOR_OR_SINK_NOT_IN_ALLOWLIST`, or say "any `STREAMING_REAL_TIME_MODE.*` error" (stop rule 2 already does). | Primary-source mismatch found in section 1. |
| A5 | Frozen predictions, P1 and P2 | Re-derive before freeze: the 68-LOC Kafka slice (`streaming/docker-compose.yml` lines 10-18 and 42-101, plus `init-topics.sh`) against the current file, because the Kafka slice is a frozen constant and the compose may have moved since 2026-11-25. Also P2's own-file ranges (12-18, 5-8, about 6, 25-50) are guesses; keep as predictions but note they are written before any file exists. | Line ranges rot; the scorer recomputes and a mismatch is a deviation. |
| A6 | "Versions", Arms (R, F cited) | Add a sentence: B and S now also have the 12-03/12-04 chrony-clean v3 replication numbers (`results/v3-rep-2026-12-03/`, `results/v3-rep2-2026-12-04/`); the S figures used in decision rules (S window-close p50 1.8-2.6 s, 12-35 s knowable-to-alert) are pre-chrony 11-07 numbers, and v4 re-runs B and S in every trial, so the v4 trial values govern. R's 5.441 s comparator in the H-STREAMING-02 downgrade rule is pre-chrony; the rerun outcome (still unscored) may change it, so name which R figure the rule uses before freezing. | The downgrade rule (P knowable-to-alert p50 at or below R's 5.441 s) cites a comparator that the replication may supersede. Decide: freeze to 5.441 s as stated, or to the clean replication value once scored. Owner question. |
| A7 | Run budget | Rewrite to match the plan row: freeze under 1 session, build 2-3, harness 1, smoke 1, scored about 1.5 h attended + about 11 h unattended. Add the 7-thread slowdown caveat (v4 20x trials may run slower than the 8-min estimate; the three 1x trials are wall-clock-bound at about 2 h 15 min each and unaffected). | Estimate predates the cap. |
| A8 | Status line | Keep "agent-drafted, not owner-reviewed line by line"; add a one-line owner sign-off slot ("owner reviewed: yes/no, date") so the freeze records who read it. | Weight of the prereg depends on it (the prereg says so itself). |
| A9 | Dedup leg D | Decide whether D stays in the freeze. It needs a second Spark container, a second topic, a replayer flag and 30 IOC literals, about a third of the build. Option: freeze W (main arm) now and register D as a dated amendment before its own run. | Reduces the freeze-to-first-run gap; owner call. |

Nothing else in the design needs to change: arms, detection, answer gate, fault P1, measures and stop rules stand.

## 4. Harness build plan (nothing created yet)

Reuse from v3/v2 unchanged: `batch/*`, `streaming/*` (compose, SQL job, producer, drain, `init-topics.sh`), `v2/compare4.py`, `v2/latency4.py`, `v3/clock_watch.py`, `gen_corpus.py`, `data/`.

Files to create, all new, none editing B or S:

| File | Basis | Notes |
|---|---|---|
| `spark/Dockerfile` | S's `streaming/Dockerfile.flink` pattern | `FROM apache/spark:4.3.0-scala2.13-java21-python3-ubuntu@sha256:<full digest read at pull>`; bake `spark-sql-kafka-0-10_2.13:4.3.0` and transitive jars at build; tag `smx-spark-kafka:4.3.0`. |
| `spark/docker-compose.yml` | v3 `risingwave/docker-compose.yml` | service `smx-spark`, joins network `smx-stream-net` (external) so it reaches `smx-kafka`; named volume `smx-spark-checkpoints`; `smx-` prefix. |
| `spark/rtm_detect.py` | new | PySpark job exactly as the prereg's Detection bullet: `local[4]`, `spark.sql.shuffle.partitions=2`, AQE off, 2 s watermark, 60 s window on (user, src_ip), `count>=5`, `outputMode("update")`, `trigger(realTime="10 seconds")`, Kafka sink to `smx-alerts-spark`. |
| `spark/init-topics.sh` | copy of `streaming/init-topics.sh` | creates `smx-alerts-spark` only. |
| `spark/consume_alerts_spark.py` | copy of `streaming/consume_alerts.py` | topic and output file changed; dedup on (user, src_ip, window_start). |
| `faults/recover_p1.sh` | `faults/recover_*` pattern | `# Step 1:` marker only. |
| `v4/run_trial_v4.sh` | `v3/run_trial_v3.sh` | add P up/sinks/replay, keep `V3_RESULTS_SUBDIR` style variable (`V4_RESULTS_SUBDIR`), drop R; run the same B and S steps. |
| `v4/run_scored_v4.sh` | `v3/run_scored_v3.sh` | three 20x, P1 on full corpus at 20x, three 1x, then D trials if D stays in. "No re-runs". |
| `v4/run_overnight_<date>.sh` | `v3/run_overnight_2026-12-04.sh` | keep the chrony 10 ms refusal, 20 GB `MemAvailable` refusal, 5-minute chrony log, 5 s cpuset enforcer and `taskset -c 0-6`; add `docker pull` is NOT in the wrapper (pull and pin in the build session, off the timed path). |
| `v4/score_v4.py` | `v3/score_v3.py` | three-arm gate, Kafka-slice recount against 68, P1 steps from `# Step N:`, update re-emission and raw-duplicate counters, knowable-to-alert baseline. |
| edits to `v2/sampler.py`, `v2/measure_complexity_v2.py`, `v2/faults_v2.py` | additive | P container and process patterns, P file list, P1 definition; the prereg's Harness paragraph already names these. Keep edits additive so v2/v3 behavior is unchanged (diff must show it). |
| `PRE-REG-...sha256` | | covers prereg plus all of the above before the first scored run. |

Build order: (1) clock and cpuset gate wrapper; (2) Dockerfile + smoke the four unverified items on one 100x throwaway; (3) job + drain + gate on a 100x trial; (4) P1 smoke; (5) scorer; (6) D leg last if kept. Stop rule 6 (four sessions) and stop rule 3 (three equality-fix iterations) apply.

## 5. Hours estimate

| Phase | Hours (agent or operator) |
|---|---|
| Prereg edits A1-A9 and owner read | 1.5 to 2 |
| Freeze commit, `.sha256` | 0.25 |
| Build P (Dockerfile, compose, job, drain, recover script) | 4 to 6 |
| Harness additions and scorer | 3 to 4 |
| Smoke (100x trial, P1 smoke, D smoke if kept) | 2 to 3 |
| Scored runs (3 x ~8 min 20x, P1 ~10 min, 3 x ~2 h 15 min 1x, optional 2 D trials) | about 1.5 attended + about 7 to 11 unattended, at 7 threads and quiet box |
| Score, RESULTS, ledger, gate (karen, validator, contradiction) | 3 to 4 |
| Total | about 15 to 20 working hours plus one overnight; consistent with the plan's "5 to 7 sessions plus about 11 h unattended" |

## 6. Open owner questions

1. Freeze W only and amend D in later (A9), or freeze both?
2. Which R freshness comparator does the downgrade rule use (A6): the pre-chrony 5.441 s as written, or the clean-replication value?
3. `clock_watch.py` threshold: pass 0.1 s to match the prereg (recommended) or amend the prereg to 0.2 s (A3)?
4. Plan rank is 5 of 10 and predicted delta is 0; confirm this still beats the v3 replication and DuckDB sweep for the next slot.

## Owner rulings applied 2026-12-04 ("accept recs")

- Spark leg D is amended in later, not frozen now, because the harness does not exist.
- The downgrade rule's R comparator is the 20x trial median.
