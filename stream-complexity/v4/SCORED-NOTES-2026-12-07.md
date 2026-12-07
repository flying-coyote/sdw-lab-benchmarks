# Spark RTM scored run notes, 2026-12-07

Scored run under `PRE-REG-stream-complexity-spark-rtm-2026-11-25.md` (frozen at lab `4601667`, hash checked by the driver before each phase). Output is in `results/v4-scored-2026-12-07/`. This file records what changed in the harness after the freeze, what happened during the run, and what each trial scored. It does not interpret the result against the pre-registered claims; that goes in RESULTS once the three 1× trials have run.

## Harness changes after the freeze

Two changes, both made on 2026-12-07 before any scored trial counted, and both covered by the new hash file `v4/HARNESS-2026-12-07.sha256` (which supersedes `HARNESS-2026-12-06.sha256` for the scored run).

1. **New driver, `v4/run_scored_v4.sh`.** The pre-registration's clock rule ("Hardware and clock", as amended by Addendum 2) needs the 2-second probe and the 5-minute `chronyc tracking` log running for the whole trial, and the per-trial void test applied afterwards, and none of the frozen files did that across trials. The driver starts `../ocsf-vortex-format/clockprobe.py` (pinned to cpuset 0-6) and the chrony loop once per phase, records each trial's CLOCK_MONOTONIC start and end in `trial-windows.tsv`, applies the void test (a consecutive probe delta off 2 s by more than 50 ms, or a probe gap over 10 s), re-runs a void trial once, stops after two voids in a row (stop rule 1), and stops on a cpuset 0-6 busy median above 90 % on a 20× trial (stop rule 6). It adds no step to any arm and changes no scored config.
2. **Wrapper fix, `v4/run_wrapped_v4.sh`.** The frozen wrapper still refused to start when the chrony `System time` offset was over 10 ms, which is checklist item A3 as written before Addendum 2. The pre-registration says that reading "is reported per trial as a second view and does not gate a start or void a trial", so the refusal was replaced by a log line that reports the offset. Nothing else in the wrapper changed; the 06:00 to 07:30Z refusal and the cpuset 0-6 enforcer are as frozen.

## The refused first attempt

The first 20× phase (started about 03:39Z) refused all three trials at the wrapper's old offset gate (offset about 0.9 s slow of NTP, the PHC0-versus-NTP disagreement Addendum 2 describes), so no arm ran. Its logs are kept as `driver-20x-refused-0339Z.log`, `clockprobe-2s-20x-refused-0339Z.tsv` and `chrony-20x-refused-0339Z.log`, and the first three rows of `trial-windows.tsv` (rc 2, clock untestable) are those refusals. They are not trials and are not counted.

## Clock view by trial

`clockprobe.py` reports three things per trial. `literal_50ms_flag` and `gap_void` are this pre-registration's void conditions. `step_void` uses the 10 ms threshold of the common-engine freeze ruling the probe was written for (its docstring), so here it is a reported second view and does not void a trial. `v3/clock_watch.py --threshold 0.1` ran inside every 20× trial and logged no step (1,086 checks each).

Start offsets (`chronyc`, reported, not gated): 20×-1 0.923 s slow, 20×-2 0.952 s slow, 20×-3 0.980 s (the chrony line reads 0.00015 s fast of NTP in the same sample, which is the PHC0-versus-NTP disagreement, not a step).

## Results

| Trial | Gate (B, S, P rows) | Knowable-to-alert median, B / S / P | cpuset 0-6 busy median | Clock (max dev from 2 s, max gap) | Void? |
|---|---|---|---|---|---|
| P1 | 30/30 after recovery, 0 missing, 0 extra, 0 duplicates | n/a | n/a | 17.02 ms, 2.017 s (243 intervals) | clean |
| 20×-1 | PASS, 30 / 30 / 30, identical keys | 3.3618 / 1.2660 / 0.0418 s | 16.96 % | 1.426 ms, 2.0013 s | clean |
| 20×-2 | PASS, 30 / 30 / 30, identical keys | 3.3904 / 1.2767 / 0.0348 s | 20.51 % | 10.172 ms, 2.0011 s (`step_void` true at 10.351 ms) | clean |
| 20×-3 | PASS, 30 / 30 / 30, identical keys | 3.4708 / 1.2763 / 0.0344 s | 20.82 % | 12.006 ms, 2.0018 s (`step_void` true at 12.167 ms) | clean |

All three 20× trials pass the gate and none is void under this pre-registration's clock rule. Two of the three (20×-2 and 20×-3) carry a wall-versus-monotonic step between 10 and 13 ms, which would void them under the 10 ms common-engine threshold but sits well inside this run's 50 ms rule; `clock_watch.py` (100 ms threshold) logged nothing in any of them (1,085 to 1,086 checks). The highest cpuset 0-6 busy median was 20.82 %, far below stop rule 6's 90 %.

P1 scored 1 operator step, a 0.26 s recovery script, 31.49 s from kill to infrastructure restored and 41.44 s from kill to the first new correct alert; the output file grew from 13 rows to 30. P1's raw topic carried 86 records for the 30 keys, 52 of them update re-emissions and 4 exact duplicates written around the restart, so the raw topic is at-least-once across a kill; the deduplicated output had no duplicate keys. In the three 20× trials P's raw topic carried 82 records (52 re-emissions, 0 duplicates).

## Disclosures

- **P1 clock window.** The driver logged P1 as untestable because its check ran before a probe sample existed after the trial end (the `sleep 5` sat before the end timestamp; fixed in the driver before the 20× phase). The check was re-run offline against the same probe file with the end set to the last probe sample, 1.7 s before the recorded end; the P1 runner's done line (03:48:01Z) falls before that sample, so the measured window is covered. P1 does not run `clock_watch.py`.
- **Outside-cpuset void (stop rule 5).** During P1 and the three 20× trials the wrapper re-applied `docker update --cpuset-cpus 0-6` every 5 s but logged nothing when it found a container outside the set, so for those four trials this run can neither show nor rule out a void under rule 5. Before the 1× trials (2026-12-07, about 06:45Z) the wrapper gained one log line, `CPUSET-CORRECTION <UTC> <container> was '<cpuset>' -> 0-6`, written to the driver log beside each trial's start and end lines; nothing else changed. It was tested on a throwaway `smx-` container (one line on the first correction, silence afterwards). The wrapper's new hash is in `v4/HARNESS-2026-12-07b.sha256`, which supersedes `HARNESS-2026-12-07.sha256` for the 1× trials and differs from it only on `v4/run_wrapped_v4.sh`. Corrections right after each `docker compose up` are expected, because containers start uncapped; only a correction timestamped inside a measured window counts toward rule 5.
- **The 06:00 to 07:30Z window.** The wrapper refuses to start inside it, but no cron job on the box runs in that window (checked 2026-12-07). The window is left frozen as written; an amendment would be needed to drop it.
- **1× trials.** The pre-registration's only timing rule is that no arm starts between 06:00 and 07:30Z; its planning table assumed a night run, which is not a rule. The three 1× trials ran back to back from 07:31:19Z to 13:50:46Z on 2026-12-07, with the other session on the box keeping CPUs 0-6 quiet for the window. All three passed the gate, none was void, and every `CPUSET-CORRECTION` line is timestamped before its trial's replay start. Scores and the verdict against the frozen claims are in `v4/RESULTS-v4-spark-rtm-2026-12-07.md`.
