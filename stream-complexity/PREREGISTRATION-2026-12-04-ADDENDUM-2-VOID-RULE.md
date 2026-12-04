# Addendum 2 2026-12-04: what voids a trial in the v3 rerun (owner ruling 2026-12-04, "accept recs")

Status: written before the rerun `results/v3-rep2-2026-12-04/` is scored. Amends the void rule in `PREREGISTRATION-2026-12-03-ADDENDUM-CHRONY-REPLICATION.md` and `PREREGISTRATION-2026-12-04-ADDENDUM-RERUN.md`.

Why: `CLOCK-FINDING-2026-12-04.md` shows `chronyc tracking` reports an offset against whichever reference chronyd selected, and PHC0 and the NTP server at 23.155.72.147 disagree by about 0.785 s, so a 10 ms offset flag fires on roughly half of samples without any clock step. Every metric here is a duration, which a constant offset does not change.

Rule from now on: a trial is void if the wall clock steps or changes rate during it, tested on `clockprobe-2s.tsv` as a consecutive wall-clock delta that differs from the sampling interval (2 s plus loop time) by more than 50 ms, or if the probe has a gap longer than 10 s inside the trial. The 10 ms offset flags are still reported per trial as a second view, and a trial that is clean under the step test but flagged under the old rule is reported as such, not dropped. Arms, metrics, thresholds, predictions and the other stop rules are unchanged.

Not settled: which of the two clocks is correct in absolute terms. That needs a host-clock reading against a second NTP source.
