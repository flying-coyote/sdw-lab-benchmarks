---
type: benchmark-spec
title: "PRE-REG: H-IMPL-01 magnitude bench, redundancy and on-call proxy (stream-complexity v4-HA)"
status: freeze-ready
created: 2026-12-06
frozen-at: "pending main-session freeze commit"
frozen-by: "pending main session (agent-drafted 2026-12-04, freeze review and operator-rule table by an agent 2026-12-06; not owner-reviewed, $0 local bench)"
supersedes-draft: PREREGISTRATION-DRAFT-2026-12-04.md
hypotheses: [H-IMPL-01]
evidence-tier: B
depends_on:
  - "stream-complexity/PRE-REG-stream-complexity-v2-2026-11-03.md"
  - "stream-complexity/results/RESULTS-v2-2026-11-03.md"
  - "stream-complexity/PRE-REG-stream-complexity-risingwave-2026-11-07.md"
tags: [h-impl-01, stream-complexity, redundancy, on-call-proxy, pre-registration]
---

# PRE-REG: H-IMPL-01 magnitude bench, redundancy and on-call proxy (2026-12-06)

**Status: FREEZE-READY, not run.** Drafted 2026-12-04 and reviewed for freeze on 2026-12-06 (changes listed in "Freeze review" at the end). Under methodology section 12 the freeze is the main session's commit of this file with `PREREGISTRATION-2026-12-06.md.sha256` beside it. The hash was computed over this text with `frozen-at` reading "pending main-session freeze commit", so the commit hash goes in the commit message and the ledger row, and editing the `frozen-at` line afterwards would break the hash. Compose files, recover scripts, the probe set and the counters join the hash once they exist and before the first scored run. Every number and rule below is fixed at that commit, and a later change is a dated amendment appended below this text. No container, install or harness has been touched in writing it. Public material only: it cites the lab's own preregs and results and nothing from any employer.

## Why this bench

H-IMPL-01 sits at 2/5 on direction only (`book-critical-hypotheses.md:368-386`; `BENCH-LOOP-STATE.md:462,467-469`). The v2 and v3 benches measured operational surface with every arm single-node, and the v2 prereg says so itself ("no arm has redundancy, so the redundancy and staffing clauses of H-IMPL-01 are untouched", threats section). The hypothesis text names three cost drivers: specialized staffing, higher infrastructure redundancy, and incident management complexity. This bench goes after the second and third on one host, and it does not touch staffing, which a single-host bench cannot measure.

## Question

When both the canonical streaming stack and the batch path are given a redundant topology that survives a single component failure, does the streaming stack's operational premium over batch (moving parts, config LOC, operator steps, health-check alerts a human would see) grow, hold or shrink, relative to the single-node premium measured in v2 (4.00x moving parts, 1.504x config, 1.33x recovery steps)?

I expect it to grow on moving parts and config and to shrink on recovery steps, because redundancy is supposed to absorb faults, and I do not expect a single headline multiplier to come out of it.

## Arms (same v2 detection, corpus seed 20260719, 500,000 events, 30 ground-truth alerts)

- **B, S (controls, re-run).** The v2 batch arm (DuckDB 1.5.3, bare process) and the v2 Kafka 4.3.1 + Flink 2.2.1 arm, unedited, re-run in the same trials so the paired comparison shares a clock and a day. The 11-03 numbers are cited as history and never pooled.
- **B-HA (new).** Two identical batch worker processes on the host. One holds an exclusive `flock` lease on a lease file, the other polls the lease every 5 s and takes over when it frees. Output is committed by atomic write-then-rename keyed by window, so a takeover that re-processes a window cannot duplicate or truncate an alert. This is the cheapest batch redundancy that I can defend as a real design, and the choice is the author's, which is a threat listed below.
- **S-HA (new).** Kafka 4.3.1 in KRaft with three combined broker/controller nodes, replication factor 3, `min.insync.replicas=2`, `acks=all` on the producer; Flink 2.2.1 with two JobManagers under ZooKeeper-based HA (one ZooKeeper container; a 3-node ensemble is out of scope and named as a limit), checkpointing to a named volume, one TaskManager whose job the surviving JobManager restores; the same sink consumer as S. Images are pinned by digest in "Pinned versions" below and never `latest`. S-HA containers are named `smh-*` so they cannot collide with the `smx-*` containers of S, which runs unedited in the same trials. If Flink 2.2.1 HA cannot be brought up in two smoke attempts, the arm is dropped with a dated note and the bench reports B-HA against B and S only, which is a smaller but still valid design.

Not in scope: RisingWave, Feldera, any managed service, a second host, Kubernetes.

## Metric definitions (all computed by scripts from files the arms write, none typed by hand)

1. **Moving parts**: engine + sink-adapter units, median of 10 s mid-run samples, same inclusion rule as v2 (generator, replayers and checker are harness and excluded).
2. **Config LOC**: the v2 frozen counting rule over each arm's compose files, SQL, job and deploy scripts, lease or HA configuration included.
3. **Operator steps**: `# Step N:` markers in each fault's recover script, same as v2.
4. **Human-action alerts (on-call proxy, new).** A fixed set of health probes runs every 5 s against each arm, defined below before any run. A probe breach that persists past its grace period counts as one alert. The set is: any container or process exited unexpectedly (grace 0 s); Kafka under-replicated or offline partitions greater than 0 (grace 10 s, S-HA only); Flink job not RUNNING or leader changed (grace 10 s, S and S-HA); output file not growing for more than 60 s while input is flowing (all arms); lease unheld for more than 15 s (B-HA only). The metric per fault is the count of distinct alerts; the metric per arm is the total over the battery. This is a proxy for pages, defined by me, and it is not a measure of staffing or hours.
5. **Alerts needing a judgment branch (new).** The subset of the operator steps in which the recover script contains a conditional the operator must decide (for example, which rewind point to use). Counted from the script by a grep for the marker `# DECISION:`. The recover scripts do not exist at freeze, so what is frozen is the rule table under the fault battery: a script may carry a `# Step N:` or `# DECISION:` marker only where that table names one, the scripts join the `.sha256` before the first scored run, and a script that needs a step the table does not name is a dated Deviation.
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

Each recover script is written to the frozen rule below before the run, and a rule changed after a run is a dated Deviation.

### Frozen operator rules and counting definitions (written 2026-12-06, before any script or run)

Counting definitions, fixed here because the scripts are written after the freeze and P3 and P5 would otherwise be under the author's control:

- A **step** is one operator command or one check the operator must make before the next command, needed for the arm to **resume emitting correct alerts**. It is marked `# Step N:` as in v2. Anything the system does unattended (leader election, lease takeover, client retry, checkpoint restore) is 0 steps.
- The operator does nothing for the 30-second hold. After the hold the operator waits up to **120 wall-seconds** for unattended recovery before taking any conditional step; "recovered" means the arm's probe set is green and the output file is growing.
- A **restore-redundancy step** is a command that returns the arm to its full redundant topology after the service has already recovered (for example starting a replacement for a killed standby). It is marked `# Restore N:`, reported in its own column, and kept out of P3, P5 and the premium ratios, because v2's single-node arms have no counterpart to it. The report shows the step ratio both without and with these steps.
- A **judgment-branch step** is a step whose command or argument depends on a value the operator reads from the system at recovery time (which checkpoint, which offset, whether the job is running). It is marked `# DECISION:`.
- The v2 control faults B1 to B3, S1 and S2 keep their v2 scripts and v2 rules (`../stream-complexity/PRE-REG-stream-complexity-v2-2026-11-03.md:86-91`) unedited.

| ID | Frozen operator rule after the 30 s hold | Steps the script may carry |
|---|---|---|
| BH1 | Nothing re-driven. The standby takes the lease within its 5 s poll and re-processes the interrupted window through the write-then-rename commit. | 0 steps. Restore 1: start a replacement worker. |
| BH2 | Nothing re-driven; the lease holder is untouched. | 0 steps. Restore 1: start a replacement standby. |
| BH3 | The v2 B3 rule: operator steps are whatever it takes for the job to process the complete file (zero if it retries, otherwise the documented manual steps, counted). This count is inherited as "observed" and so stays open after the freeze, as it did in v2. | As observed under that rule, each marked; a DECISION marker only if the operator must choose which window to reprocess. |
| SH1 | Nothing re-driven. The producer retries under `acks=all` against the new partition leader and the Flink source follows it. | 0 steps. Restore 1: `docker start` the killed broker. |
| SH2 | Nothing re-driven. The standby JobManager takes leadership through ZooKeeper and restores the job from the latest completed checkpoint. If the job is not RUNNING at the end of the 120 s wait: Step 1, DECISION, resubmit the job from the latest completed checkpoint in the checkpoint volume. | 0 steps, or 1 step that is a DECISION. Restore 1: `docker start` the killed JobManager. |
| SH3 | Step 1: `docker start` the TaskManager (v2's BC1 needed 1 step after a `docker kill` even under `restart: on-failure`, `../stream-complexity/results/RESULTS-v2-2026-11-03.md:68`, so no restart policy is relied on). Flink restores from the last checkpoint and re-reads the topic from the checkpointed offsets; nothing re-driven. | 1 step, no DECISION. |
| SH4 | Step 1: `docker start` the ZooKeeper container. If the job is RUNNING at the end of the 120 s wait, nothing more. Otherwise Step 2, DECISION: resubmit the job from the latest completed checkpoint. Kafka retains the input, so there is no producer rewind. | 1 or 2 steps, at most 1 DECISION. |
| SH5 | Step 1: `docker start` both killed brokers (one command). Step 2: check that the topic's in-sync replica count is at least 2 before going on. If the job is not RUNNING at the end of the 120 s wait: Step 3, DECISION, resubmit from the latest completed checkpoint. The replayer follows the v2 S1 rule (it pauses on send failure and resumes from the first event the brokers did not acknowledge), which is harness behaviour and not an operator step. | 2 or 3 steps, at most 1 DECISION. |

Against this table P3's ranges (SH1 0, SH2 0 to 1, SH3 1, SH4 1 to 2, SH5 2 to 4, BH1 0, BH2 0, BH3 2) can each still miss on the conditional branches and on BH3, and P5's "S-HA at least 2" is met only if at least two of the three conditional resubmits fire, so neither prediction is settled by the table itself.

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

## Pinned versions and ports

Verified 2026-12-06 against the Docker Hub registry API and the local image store; nothing was pulled.

| Component | Pin | Note |
|---|---|---|
| Kafka (S and S-HA) | `apache/kafka:4.3.1@sha256:77e3df9054047a88b520d0cc46e16696d3b22022e1d580aeccd2632df6532837` | index digest, equal to the image on disk |
| Flink (S and S-HA) | the built image on disk `smx-flink-kafka:2.2.1` (`sha256:8caadad04a18...`, from `flink:2.2.1-scala_2.12-java11`), reused and not rebuilt | the `flink:2.2.1` tag was re-pushed on 2026-12-02 (index `sha256:c60ed0008fade82a7c3ac84652a2a31bdf3918f88f720316345d1c59158cb3c6`), so a rebuild would change S against its v2 history; the full local image ID is written into the compose file and the hash before the first scored run |
| ZooKeeper (S-HA) | `zookeeper:3.9.7@sha256:3b6f2194309c5db3314a1c3a27ac6698b3e1145679983782a9402510b8789086` | pushed 2026-12-01. Flink 2.2.1 builds against ZooKeeper client 3.7.2 and Curator 5.4.0 (`pom.xml:147,150` at tag `release-2.2.1`); a 3.7.2 client against a 3.9.7 server is not something I verified, so it is settled at smoke under the two-attempt rule in Arms |
| DuckDB (B, B-HA) | 1.5.3 | lab `requirements.txt` |

Flink HA configuration keys, from the Flink 2.2 ZooKeeper HA documentation (nightlies.apache.org, `flink-docs-release-2.2`, read 2026-12-06; Tier B for what the feature does): `high-availability.type: zookeeper`, `high-availability.storageDir`, `high-availability.zookeeper.quorum`, `high-availability.zookeeper.path.root`, `high-availability.cluster-id`. I did not verify that the ZooKeeper HA services ship inside the stock `flink` image without an added jar; smoke settles it.

Ports: no S-HA or B-HA service publishes host 8181 or 8182 (taken by the `moar-*` stack, `~/security-data-that-works/docker/compose.yml:115,196`) or any host port S already uses. The S-HA bootstrap and Flink REST host ports are chosen at build, checked against `ss -ltn` and both compose trees, and written in the compose file that joins the hash. If a chosen port is taken at bring-up, stop; do not move another stack.

## Thresholds and stop rules

- **Clock**: the owner-ruled step test from `../stream-complexity/PREREGISTRATION-2026-12-04-ADDENDUM-2-VOID-RULE.md`, applied here because this bench shares that harness and host. A 2-second wall-clock probe (`../ocsf-vortex-format/clockprobe.py`) and `../stream-complexity/v3/clock_watch.py --threshold 0.1` run for the whole trial; a trial is void, and re-run once, if a consecutive probe delta differs from the sampling interval (2 s plus loop time) by more than 50 ms or the probe has a gap over 10 s inside the trial. `chronyc tracking` and `chronyc sources` are logged every 5 minutes with full output kept, and the 10 ms offset flag is reported as a second view that voids nothing, since the PHC and NTP sources on this box disagree by about 0.785 s (same addendum). The 12-04 draft of this line used the 10 ms rule that the addendum replaced.
- **Threads and memory**: containers pinned to cpuset 0-6 (7 threads) by `docker update --cpuset-cpus 0-6` after bring-up and re-applied every 5 s by the wrapper, as the 12-04 rerun did; host processes (both batch workers, replayers, drains, probes, sampler) run under `taskset -c 0-6`; no step runs wider, and a container found outside 0-6 during a trial voids it. Three Kafka nodes, two JobManagers and a TaskManager are small against the 48 GB WSL allocation, but `docker stats` peak memory is logged and any run above 36 GB resident stops.
- **Stop**: 3 harness-bug failures in smoke for one arm, then that arm is dropped with a dated note; any answer-equality failure on a control arm halts scoring until explained; disk under 50 GB free on `/` halts pulls; a hang or a 1-minute load average over 10 for 5 minutes halts the run (the cap is 7 CPUs, and the 12-04 draft's figure of 14 was the full processor count, which the cap exists to stay under), because the box hard-hung under a 12-thread bench on 2026-11-25.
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

About 8 to 13 build and write sessions plus 4 to 5 hours unattended machine time at 7 threads, $0 cloud and no paid model calls. No scored step starts between 06:00 and 07:30Z (overnight plan 2026-12-03, section 5). There is no 1x trial, because freshness is not the target of this bench.

## Owner input

- **The design needs none.** It is single-host, uses only public images, spends nothing, claims no confidence move, and sends nothing outside the machine. The freeze is a commit by the main session, which is a hub-side action and not a ruling.
- **Needs owner input only if the design is widened** (none of these is in this design): a second host (hardware or cloud spend, the other route the 11-05 Next Action names); a human stopwatch for operator-minutes (the FSI stopwatch row is operator-gated, `BENCH-OVERNIGHT-PLAN-2026-12-03.md` row 10); any Feldera or Enterprise arm, whose Terms of Service are unread (`BENCH-LOOP-STATE.md:467-469`); any outward quote, deploy or post of a number; any H-IMPL-01 confidence move (these go through karen, hypothesis-validator, contradiction-detector, then his ruling).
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

- Create `~/sdw-lab-benchmarks/h-impl-01-magnitude/results/RESULTS-<date>.md` (and the result JSON beside it), beside this pre-registration and its `.sha256`.
- `~/sdw-lab-benchmarks/stream-complexity/README.md` (pointer to the new bench).
- `~/project1/01-knowledge-base/hypotheses/book-critical-hypotheses.md`, H-IMPL-01 Evidence Update and Next Action lines, only after the gate and with no score edit unless he rules.
- `~/project1/01-knowledge-base/MASTER-HYPOTHESIS-TRACKER.md` only if the gate moves a score.
- `~/project1/02-projects/securitydataworks/BENCH-LOOP-STATE.md` (near lines 455-475, the OWED line), `BENCHMARK-BACKLOG.md`, `BENCH-OVERNIGHT-PLAN-2026-12-03.md` (row 3 and the rank 9 line), and `PRE-REGISTRATION-LEDGER.md`.
- Book ch04 and ch07 and the site's streaming pages only after the publish gate, with the direction-only and proxy caveats carried verbatim.

## Default applied 2026-12-04 (main session)

- B-HA's flock-lease design is accepted as the batch counterpart for the first run. A second host, a stopwatch arm or a Feldera arm would need the owner and are not included.

## Freeze review 2026-12-06 (agent, before any freeze)

Changed from the 12-04 draft: `frozen-at` and `frozen-by` lines added; the operator-rule table and counting definitions written into the pre-registration (the draft left them to script headers that do not exist, which would have let step and decision counts be set after the freeze); the `# DECISION:` requirement restated against that table; image pins, Flink HA keys and a port rule added; the clock rule moved to the owner-ruled step test; the thread cap given its mechanism; the load-average stop lowered from 14 to 10; a no-start window added. Predictions P1 to P7 and the decision rules are unchanged. The rule table is agent-written and has not been read by the owner.
