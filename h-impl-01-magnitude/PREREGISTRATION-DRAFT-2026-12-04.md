---
type: benchmark-spec
title: "PRE-REG DRAFT: H-IMPL-01 magnitude bench, redundancy and on-call proxy (stream-complexity v4-HA)"
status: draft-unfrozen
created: 2026-12-04
hypotheses: [H-IMPL-01]
evidence-tier: B
depends_on:
  - "stream-complexity/PRE-REG-stream-complexity-v2-2026-11-03.md"
  - "stream-complexity/results/RESULTS-v2-2026-11-03.md"
  - "stream-complexity/PRE-REG-stream-complexity-risingwave-2026-11-07.md"
tags: [h-impl-01, stream-complexity, redundancy, on-call-proxy, pre-registration, draft]
---

# UNFROZEN DRAFT

**Status: UNFROZEN DRAFT, written 2026-12-04, not run, not committed.** Nothing here binds until a freeze commit adds this file under its final name with a `frozen-at` stamp and a `.sha256`, as the v2 and v3 preregs did, and until then every number below may be edited without a Deviations note. No container, install or harness has been touched in writing it. Public material only: it cites the lab's own preregs and results and nothing from any employer.

## Why this bench

H-IMPL-01 sits at 2/5 on direction only (`book-critical-hypotheses.md:368-386`; `BENCH-LOOP-STATE.md:462,467-469`). The v2 and v3 benches measured operational surface with every arm single-node, and the v2 prereg says so itself ("no arm has redundancy, so the redundancy and staffing clauses of H-IMPL-01 are untouched", threats section). The hypothesis text names three cost drivers: specialized staffing, higher infrastructure redundancy, and incident management complexity. This bench goes after the second and third on one host, and it does not touch staffing, which a single-host bench cannot measure.

## Question

When both the canonical streaming stack and the batch path are given a redundant topology that survives a single component failure, does the streaming stack's operational premium over batch (moving parts, config LOC, operator steps, health-check alerts a human would see) grow, hold or shrink, relative to the single-node premium measured in v2 (4.00x moving parts, 1.504x config, 1.33x recovery steps)?

I expect it to grow on moving parts and config and to shrink on recovery steps, because redundancy is supposed to absorb faults, and I do not expect a single headline multiplier to come out of it.

## Arms (same v2 detection, corpus seed 20260719, 500,000 events, 30 ground-truth alerts)

- **B, S (controls, re-run).** The v2 batch arm (DuckDB 1.5.3, bare process) and the v2 Kafka 4.3.1 + Flink 2.2.1 arm, unedited, re-run in the same trials so the paired comparison shares a clock and a day. The 11-03 numbers are cited as history and never pooled.
- **B-HA (new).** Two identical batch worker processes on the host. One holds an exclusive `flock` lease on a lease file, the other polls the lease every 5 s and takes over when it frees. Output is committed by atomic write-then-rename keyed by window, so a takeover that re-processes a window cannot duplicate or truncate an alert. This is the cheapest batch redundancy that I can defend as a real design, and the choice is the author's, which is a threat listed below.
- **S-HA (new).** Kafka 4.3.1 in KRaft with three combined broker/controller nodes, replication factor 3, `min.insync.replicas=2`, `acks=all` on the producer; Flink 2.2.1 with two JobManagers under ZooKeeper-based HA (one ZooKeeper container; a 3-node ensemble is out of scope and named as a limit), checkpointing to a named volume, one TaskManager restarting under the HA job; the same sink consumer as S. Pinned image digests are recorded at pull and never `latest`. If Flink 2.2.1 HA cannot be brought up in two smoke attempts, the arm is dropped with a dated note and the bench reports B-HA against B and S only, which is a smaller but still valid design.

Not in scope: RisingWave, Feldera, any managed service, a second host, Kubernetes.

## Metric definitions (all computed by scripts from files the arms write, none typed by hand)

1. **Moving parts**: engine + sink-adapter units, median of 10 s mid-run samples, same inclusion rule as v2 (generator, replayers and checker are harness and excluded).
2. **Config LOC**: the v2 frozen counting rule over each arm's compose files, SQL, job and deploy scripts, lease or HA configuration included.
3. **Operator steps**: `# Step N:` markers in each fault's recover script, same as v2.
4. **Human-action alerts (on-call proxy, new).** A fixed set of health probes runs every 5 s against each arm, defined below before any run. A probe breach that persists past its grace period counts as one alert. The set is: any container or process exited unexpectedly (grace 0 s); Kafka under-replicated or offline partitions greater than 0 (grace 10 s, S-HA only); Flink job not RUNNING or leader changed (grace 10 s, S and S-HA); output file not growing for more than 60 s while input is flowing (all arms); lease unheld for more than 15 s (B-HA only). The metric per fault is the count of distinct alerts; the metric per arm is the total over the battery. This is a proxy for pages, defined by me, and it is not a measure of staffing or hours.
5. **Alerts needing a judgment branch (new).** The subset of the operator steps in which the recover script contains a conditional the operator must decide (for example, which rewind point to use). Counted from the script by a grep for the marker `# DECISION:`, which the recover scripts must contain before freeze.
6. **Correctness**: answer equality 30/30 against ground truth, pairwise identical, plus post-fault missing / extra / duplicates in the output file, as in v2.
7. **Premium ratios**: S-HA over B-HA, and S over B, on metrics 1 to 5, exact arithmetic with no rounding (v2's knife-edge at 1.504 against 1.5 is the lesson, so "within 1.5x" means a ratio of 1.500 or less, to three decimals).

## Fault battery (full corpus, 20x, kill at event-time minute 45 = replay start + 135 s, 30 wall-second hold, n=1 each, as v2)

| ID | Arm | Fault |
|---|---|---|
| B1-B3 | B | v2's three faults, re-run unedited |
| S1, S2 | S | v2's two faults, re-run unedited |
| BH1 | B-HA | kill the lease-holding worker |
| BH2 | B-HA | kill the standby worker (no takeover expected) |
| BH3 | B-HA | half-length write to the output, as B3 |
| SH1 | S-HA | kill one Kafka broker that leads the partition |
| SH2 | S-HA | kill the Flink leader JobManager |
| SH3 | S-HA | kill the TaskManager |
| SH4 | S-HA | kill the ZooKeeper container (the single point I left in, measured rather than hidden) |
| SH5 | S-HA | kill two of three brokers (loses quorum; recovery needed) |

Each recover script is written to the frozen rewind rule in its header before the run, and a rule changed after a run is a dated Deviation.

## Numeric predictions (stated before any run)

Baselines from v2: units B 1, S 4; config LOC B 131, S 197; recovery steps B 3, S 4.

- **P1 moving parts.** B-HA **2**; S-HA **8 to 10** (3 brokers, 2 JobManagers, 1 TaskManager, 1 ZooKeeper, 1 sink, plus 0 to 2 helpers). S-HA over B-HA **4.0x to 5.0x**, at or above v2's 4.00x.
- **P2 config LOC.** B-HA **155 to 190**; S-HA **300 to 420**. S-HA over B-HA **1.6x to 2.6x**, above v2's 1.504x. My weaker expectation: redundancy config in Kafka and Flink is declarative and verbose, while the lease logic in B-HA is a few imperative lines.
- **P3 recovery steps.** SH1 **0**, SH2 **0 to 1**, SH3 **1**, SH4 **1 to 2**, SH5 **2 to 4**; S-HA total **4 to 8**. BH1 **0**, BH2 **0**, BH3 **2**; B-HA total **2 to 3**. So steps do not obviously separate the arms, and I expect S-HA at or above B-HA by a factor under 3.
- **P4 human-action alerts.** Per single-component fault, S-HA fires **1 to 3** alerts against B-HA **1**. Over the battery, S-HA **at least 12**, B-HA **at most 5**, ratio **at least 2.5x**.
- **P5 judgment-branch steps.** S-HA **at least 2**, B-HA **0 to 1**.
- **P6 correctness.** 30/30 on all four arms on every clean trial. After SH4 and SH5 I expect 30/30 only after the frozen rewind rule; a miss there is a finding and not a harness bug unless the smoke shows otherwise.
- **P7 control reproduction.** B and S reproduce v2's units and LOC exactly (1 and 131, 4 and 197). A miss voids the pairing and is explained before anything else is read.

## Decision rules (frozen at freeze)

"Complexity axes" are moving parts, config LOC and alerts (P4), compared as the S-HA over B-HA ratio against the S over B ratio from the same trials.

- **PREMIUM WIDENS UNDER REDUNDANCY.** The S-HA over B-HA ratio exceeds the S over B ratio by a margin of at least 15% (relative) on at least two of the three axes, and correctness holds on both HA arms. This is a magnitude proxy leg, and it supports "higher infrastructure redundancy" only in units, LOC and alerts.
- **PREMIUM HOLDS.** The two ratios are within 15% (relative) on at least two axes. Redundancy neither adds to nor removes the premium on this detection.
- **PREMIUM NARROWS (falsifier for the redundancy clause).** The S-HA over B-HA ratio is below the S over B ratio by at least 15% on at least two axes, or B-HA needs as many alerts and units as S-HA. The redundancy clause then loses its first-party leg and the result ships the same way.
- **HA ARM NOT VALID.** Answer-equality failure or an uncertified clock voids that arm's trial; Flink HA that cannot be brought up under the stop rule below removes S-HA and ends the bench as a partial.

## Thresholds and stop rules

- **Clock**: `chronyc tracking` and `chronyc sources` logged every 5 minutes, full output kept; a trial overlapping any sample with offset 10 ms or more is voided and re-run once, the same rule as `PREREGISTRATION-2026-12-04-ADDENDUM-RERUN.md`.
- **Threads and memory**: containers pinned to cpuset 0-6 (7 threads); no step runs wider. Three Kafka nodes, two JobManagers and a TaskManager are small against the 48 GB WSL allocation, but `docker stats` peak memory is logged and any run above 36 GB resident stops.
- **Stop**: 3 harness-bug failures in smoke for one arm, then that arm is dropped with a dated note; any answer-equality failure on a control arm halts scoring until explained; disk under 50 GB free on `/` halts pulls; a hang or a load average over 14 for 5 minutes halts the run, because the box hard-hung under a 12-thread bench on 2026-11-25.
- **No re-runs to chase a number.** One re-run per voided trial for a certified-clock reason, nothing else.

## Hours estimate

| Phase | Estimate |
|---|---|
| Freeze (copy, hash, pin digests) | under 1 session |
| Build B-HA (lease worker, atomic commit, recover scripts) | 1 to 2 sessions |
| Build S-HA (3-node KRaft compose, Flink ZK-HA, scripts, probes) | 3 to 4 sessions |
| Probe and alert harness, LOC and DECISION-marker counters | 1 to 2 sessions |
| Smoke (one throwaway 100x four-arm trial, one pass of every fault) | 1 to 2 sessions |
| Scored runs: three 20x trials of four arms (about 40 min), ten HA faults plus five control faults at about 10 min each (about 2.5 h), clock-void reruns buffer 1 h | about 4 to 5 h machine time, mostly unattended |
| Score and write | 1 to 2 sessions |

About 8 to 13 build and write sessions plus 4 to 5 hours unattended machine time at 7 threads, $0 cloud. There is no 1x trial, because freshness is not the target of this bench.

## Owner input

- **The design needs none.** It is single-host, uses only public images, spends nothing, claims no confidence move, and sends nothing outside the machine. The freeze is a commit by the main session, which is a hub-side action and not a ruling.
- **Needs owner input only if the design is widened** (none of these is in this draft): a second host (hardware or cloud spend, the other route the 11-05 Next Action names); a human stopwatch for operator-minutes (the FSI stopwatch row is operator-gated, `BENCH-OVERNIGHT-PLAN-2026-12-03.md` row 10); any Feldera or Enterprise arm, whose Terms of Service are unread (`BENCH-LOOP-STATE.md:467-469`); any outward quote, deploy or post of a number; any H-IMPL-01 confidence move (these go through karen, hypothesis-validator, contradiction-detector, then his ruling).
- **One real fork worth a default** (the default is stated and taken unless he says otherwise): whether B-HA's redundancy design (flock lease, atomic rename) is an acceptable batch counterpart. Default: yes, because it is the least-effort design that survives a worker loss and I will record its LOC openly. An alternative reading, that a batch pipeline in practice relies on a scheduler such as cron or Airflow for redundancy, would add a unit to B-HA and narrow the premium; the bench reports that sensitivity in text without running it.

## Threats to validity

- Single host and one detection shape, so redundancy is process and container redundancy on one machine, not failure-domain redundancy, and a host loss is untestable.
- The B-HA design is the author's and so are the rewind rules and probe set, and the author runs and scores the bench on a hypothesis the loop would like to see move. The pre-registration is the protection, and the lease design is named above so a reader can judge it.
- ZooKeeper is a single container, so S-HA carries a deliberate single point of failure that SH4 measures; a 3-node ensemble would add units and push P1 up.
- The proxies are counts of units, lines, steps and probe alerts. They are not dollars, headcount, pager hours or incident severity, and staffing is untouched.
- Each fault is n=1, so wall-clock is a single observation and step counts are the only deterministic figure.
- Version churn: pinned tags and digests only, and a result may not hold a month later.
- Synthetic seeded corpus (injection-surface boundary: no real telemetry).

## What is not claimed

- No dollar, headcount, staffing or on-call-hour figure, and no statement that streaming costs a particular multiple of batch in production.
- No H-IMPL-01 confidence move: the file records a result, and any score change waits for the evidence gate and the owner. Magnitude evidence stays D on cost even if the premium widens, because these are operational-surface proxies.
- Nothing about Feldera, RisingWave or any other engine, and nothing about stacks other than the two arms run.
- No claim that the result generalizes past this detection, this host or these versions, and no headline percentage.

## Files a result would change

- Create `~/sdw-lab-benchmarks/h-impl-01-magnitude/results/RESULTS-<date>.md` (and the result JSON beside it), and the frozen prereg renamed from this draft with its `.sha256`.
- `~/sdw-lab-benchmarks/stream-complexity/README.md` (pointer to the new bench).
- `~/project1/01-knowledge-base/hypotheses/book-critical-hypotheses.md`, H-IMPL-01 Evidence Update and Next Action lines, only after the gate and with no score edit unless he rules.
- `~/project1/01-knowledge-base/MASTER-HYPOTHESIS-TRACKER.md` only if the gate moves a score.
- `~/project1/02-projects/securitydataworks/BENCH-LOOP-STATE.md` (near lines 455-475, the OWED line), `BENCHMARK-BACKLOG.md`, `BENCH-OVERNIGHT-PLAN-2026-12-03.md` (row 3 and the rank 9 line), and `PRE-REGISTRATION-LEDGER.md`.
- Book ch04 and ch07 and the site's streaming pages only after the publish gate, with the direction-only and proxy caveats carried verbatim.

## Default applied 2026-12-04 (main session)

- B-HA's flock-lease design is accepted as the batch counterpart for the first run. A second host, a stopwatch arm or a Feldera arm would need the owner and are not included.
