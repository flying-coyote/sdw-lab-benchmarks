# Addendum 2026-12-04: rerun of the v3 chrony-clean replication

Status: addendum to `PREREGISTRATION-2026-12-03-ADDENDUM-CHRONY-REPLICATION.md`, written before the rerun starts.

Why: the 12-03 replication (`results/v3-rep-2026-12-03/`, scoring in `SCORING-2026-12-04.md`) logged the clock hourly, and two flagged readings (0.745 s at 01:53Z, 0.91 s at 02:53Z) overlap the 1x trial (01:26-03:31Z), which the 12-03 addendum voids at an offset of 10 ms or more. The 20x trials and R1 ran in the unmonitored gap 00:53-01:53Z, so they cannot be certified clean either. The 02:53Z reading disagreed with a `chronyc tracking` call seconds later (79 ns), so I read it as a possible source flip (PHC0 vs NTP), which is unverified.

What changes: arms, metrics, thresholds, predictions and stop rules are unchanged from the frozen v3 prereg and the 12-03 addendum. Results go to `results/v3-rep2-2026-12-04/`. The clock log is sampled every 5 minutes instead of hourly, with the full `chronyc tracking` and `chronyc sources` output kept, and the 10 ms void rule is applied per trial against those samples. The 12-03 run stays on disk as a recorded, uncertified run and is not deleted or re-scored.

Prediction P4 missed in the 12-03 run at both speeds, and the clock excursion cannot explain a miss at 20x on the numbers recorded, so a clean rerun tests whether the miss repeats. Cost: about 2.6 h on the local box, 7 threads (cpuset 0-6), $0 cloud.
