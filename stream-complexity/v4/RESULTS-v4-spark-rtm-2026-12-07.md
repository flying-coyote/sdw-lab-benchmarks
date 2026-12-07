# Spark RTM (arm P) results, 2026-12-07

These results are scored against `PRE-REG-stream-complexity-spark-rtm-2026-11-25.md`, which was frozen at lab `4601667` (its hash file checks OK). The harness is `v4/HARNESS-2026-12-07b.sha256`, and every file checks OK. Run notes, the harness changes after the freeze and the clock view for P1 and the 20× trials are in `v4/SCORED-NOTES-2026-12-07.md`. Raw output is in `results/v4-scored-2026-12-07/`. The driver, chrony and sampler logs are kept on disk; the lab ignores `*.log`, so the lines this file relies on are quoted below.

## Outcome

The outcome is the predicted HOLD for H-STREAMING-02 at 3.5/5. The downgrade rule is not met, because P is within 1.25× of R on only one of the three complexity axes. The freshness rule is met (P's 1× knowable-to-alert p50 is 0.0332 s, against the 3.3006 s comparator), and P1 reached 30/30. RTM does not fail the claim, since every 1× trial's P p50 is far below 1.0 s. P sits below S on all three complexity axes, so the "does not simplify against Flink" branch does not fire either.

One prediction missed. P's knowable-to-alert p50 came in at 0.031 to 0.039 s, below the predicted 0.05 to 0.5 s band. The miss is on the fast side, but it is still a miss of the stated range, and it is reported as one. Every other P4 prediction and the P5 prediction hold.

No hypothesis confidence moves. The HOLD needs no gate, and any later rescoping of H-STREAMING-02's text is the owner's call.

## The 1× trials

| Trial | Gate | Knowable-to-alert p50, B / S / P | P min / max | Window close to alert p50, S / P | cpuset 0-6 busy, median / max | Clock (max dev from 2 s, max gap) | Void? |
|---|---|---|---|---|---|---|---|
| 1×-1 | PASS, 30 / 30 / 30, identical keys | 19.9123 / 21.7417 / 0.0332 s | 0.0099 / 0.1549 s | 2.1694 / −19.4098 s | 12.61 / 97.12 % | 12.401 ms, 2.0012 s (`step_void` true at 12.592 ms) | clean |
| 1×-2 | PASS, 30 / 30 / 30, identical keys | 19.8491 / 21.5781 / 0.0393 s | 0.0118 / 0.1370 s | 2.1564 / −19.4194 s | 12.74 / 90.00 % | 8.328 ms, 2.0009 s | clean |
| 1×-3 | PASS, 30 / 30 / 30, identical keys | 19.7950 / 21.7611 / 0.0312 s | 0.0102 / 0.1948 s | 2.1589 / −19.4355 s | 12.58 / 93.75 % | 5.711 ms, 2.0057 s | clean |

Medians of the trial medians, with the CV across the three trials:

- P knowable-to-alert: 0.0332 s, CV 12.2 %.
- S knowable-to-alert: 21.7417 s, CV 0.5 %.
- B knowable-to-alert: 19.8491 s, CV 0.3 %.

The P CV is large in relative terms, but it is spread over a few milliseconds. The scorer marked every trial `knowable_sane: true`, and no arm logged a negative knowable-to-alert. In each trial P's raw topic carried 82 records for 30 keys: 52 update re-emissions and 0 duplicates.

## Against the frozen claims

| Claim (prereg "Predictions") | Prediction | Result | Holds? |
|---|---|---|---|
| P4: P knowable-to-alert p50 at 1× | 0.05 to 0.5 s | 0.0332, 0.0393, 0.0312 s | **No**, below the band on every trial |
| P4: S knowable-to-alert p50 | 12 to 35 s, every S alert at least 7 s | 21.74, 21.58, 21.76 s; minimums 7.18, 7.20, 7.13 s | Yes |
| P4: P window close to alert p50 | −35 to −10 s on every trial | −19.41, −19.42, −19.44 s | Yes |
| P4: S window close to alert p50 | 1.8 to 2.6 s | 2.169, 2.156, 2.159 s | Yes |
| P5: equality | 30/30, pairwise identical on all three 20× and all three 1× trials | 30/30 and identical on all six | Yes |

## Decision rules

The complexity axes for P come from these sources:

- **Engine and sink units:** the scored sampler reads 3 on every trial (`samples-summary.json`, `P.engine_plus_sink` median and max 3).
- **Config LOC:** 137, from the 2026-12-06 count in `v4/SMOKE-NOTES-2026-12-06.md`. That is 69 lines in P's own files plus the 68-line Kafka slice. The counted files are unchanged under the harness hash.
- **Recovery steps:** P1's 1 operator step.

The R and S baselines are frozen in the prereg's "Baselines" paragraph: R has 2 units, 76 LOC and 3 recovery steps; S has 4 units, 197 LOC and 4 recovery steps.

| Axis | P | R | P / R | At or below 1.25× R? | S | P below S? |
|---|---|---|---|---|---|---|
| Engine and sink units | 3 | 2 | 1.50 | No | 4 | Yes |
| Config LOC | 137 | 76 | 1.80 | No | 197 | Yes |
| Recovery steps | 1 | 3 | 0.33 | Yes | 4 | Yes |

- **Downgrade candidate:** not met. It needs two of three axes, and P has one. The freshness leg (0.0332 s against 3.3006 s) and the P1 leg (30/30, 0 missing, 0 extra) both hold, but all three legs are required. The comparator is cross-run and cross-speed, as the prereg says: R's figure is a 20× median from the 2026-12-04 replication, while P's is at 1×. The 3.3006 s figure, the clean-only alternative of 3.2644 s and the pooled figures all give the same answer, because P is two orders of magnitude below each of them.
- **RTM fails the claim:** no. P's p50 is under 0.04 s on every trial, well below the 1.0 s threshold, and P1 reached 30/30.
- **Spark RTM does not simplify against Flink:** no. P is below S on all three axes.
- **HOLD (predicted):** yes. The context block is the table above.

## Validity

- **Clock rule.** None of the three trials is void: every consecutive probe delta was within 50 ms of 2 s, and no gap exceeded 10 s. 1×-1 has `step_void: true` at 12.592 ms. That flag uses the 10 ms common-engine threshold and is a reported second view here, as for 20×-2 and 20×-3. Chrony offsets at the start of each trial were 0.163 s slow, 0.408 s fast and 0.731 s slow of NTP. They are reported and did not gate a start.
- **Stop rule 5 (outside cpuset).** The wrapper's `CPUSET-CORRECTION` line fired six times per trial: once for each `smx-` container (kafka, topic-init, jobmanager, taskmanager, spark-topic-init and spark). Every correction is timestamped before that trial's replay start:
  - 1×-1: corrections 07:31:24 to 07:32:03Z, replay start 07:32:24Z.
  - 1×-2: corrections 09:37:54 to 09:38:32Z, replay start 09:38:53Z.
  - 1×-3: corrections 11:44:23 to 11:45:00Z, replay start 11:45:21Z.

  No container ran outside cpuset 0-6 inside a measured window, so rule 5 did not fire. This is the first phase where the rule can be shown, not just assumed; for P1 and the 20× trials it stays unprovable, as the scored notes say.
- **Stop rule 6** applies to 20× trials only. The 1× busy medians were 12.6 to 12.7 %. The per-sample maxima reached 90 to 97 %, which the median-based rule does not count, and they are reported here because a reader may ask.
- **Host.** At 07:31:14Z, `ollama ps` showed the other session's `gemma4:26b` still loaded ("UNTIL 30 seconds from now"). Its last request was at 07:25Z by agreement, so it had unloaded by about 07:31:44Z, before the first replay start at 07:32:24Z. The other session kept CPUs 0-6 quiet until the run ended at 13:50:46Z.
- **Speed.** The prereg's planning table assumed a night run, but its only timing rule is the 06:00 to 07:30Z no-start window. The trials ran in daytime, from 07:31 to 13:51Z, and no arm started inside that window.

## What the missed band means

The 100× smoke on 2026-12-06 read P at 0.036 s (`v4/SMOKE-NOTES-2026-12-06.md`), already below the 0.05 s floor, and the band was not re-set after it, because that would have shaped the prediction after seeing data. It looks like the floor was set too high, not that the measurement is off. I have not checked that reading against Spark's own trigger metrics, though, so treat it as the likely reading rather than a settled one. P alerts in update mode at the fifth failure, so its knowable-to-alert is close to a single trigger's processing time plus the Kafka round trip on one host. A multi-node deployment would add network hops that this single-host bench does not measure.
