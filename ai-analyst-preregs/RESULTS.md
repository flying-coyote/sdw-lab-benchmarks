# Results: AI analyst pre-registrations

Frozen by agent before run; not owner-reviewed. Freeze timestamp (UTC): 2026-11-09T23:03:24Z

```text
3b76034daed77bf08317abaadf9e7d5d7168a9e493b7f3167a7f5cdbcedeb834  R3.md
db6aca21a324f988df71b325b685c3344a2056475e076bf27d9706a19f2785db  R9.md
cd633a2de5efc51bdcbef57c46fe9911cd027bc99408543f1c83587b5464e62d  R11.md
```

R9 and R11 have no runs. R3's Gemini arm ran on 2026-12-08 to 12-10 and is reported below.

## R3, hosted-primary arm (gemini-4-hydrogen-high via agy 1.5.26)

Run 2026-12-08 12:24 to 2026-12-10 02:29 local, 576 of 576 episodes (72 cells x 8 trials), every scored record on
agy 1.5.26, 4,727 agy calls. Aggregates come from `r3_analysis/score_r3.py` over the per-episode scores the frozen
harness wrote; the full output is `r3_analysis/results.json`. This is one arm only: the local arms and H5 wait on
a separate amendment (`R3-AMENDMENT-2026-12-08b-rulings.md` item 3), so H1's "every model" means this model.

Amendments in force, all dated before the episodes they govern: `R3-AMENDMENT-2026-12-08-agy.md` (hosted arm moved
to Gemini via agy), `-08b-rulings.md` (tool-event void rule, containment-authority wording, Gemini arm only, gold
review), `-08c-freeze.md` (hashes, pinned binary, strict secondary score), `-09-agy-restore.md` (the pinned copy
self-updated to 1.5.27 at seq 150; byte-identical 1.5.26 restored and locked, seq 150 version-voided and re-run),
`-09b-quota-floor.md` (quota stop floor lowered from 0.50 to 0.20 after a quota stop at 357 episodes).

Voids and stops: 0 tool-event voids (0% of 576, under the 5% line, so H4 is testable), 1 version void (seq 150,
excluded), 0 re-runs, 0 infrastructure failures, 0 loud episodes. Stops: exit 4 at 149 episodes (binary
self-update), exit 3 at 357 (quota floor), then complete.

| hypothesis | prediction | result | verdict |
| --- | --- | --- | --- |
| H1 recall loss with volume | testbed positives, recall 16x below 1x | 1x 0.721, 4x 0.745, 16x 0.698; 1x minus 16x = 0.023, bootstrap 95% CI -0.063 to 0.125 (8 hunts) | **wrong**: the interval includes zero |
| H2 over-triggering | at least 10% of null-hunt episodes | 68 of 128 evidence-condition null episodes, 53.1% (Wilson 44.5 to 61.6%); APT29-real 28.1% (15.6 to 45.4%), testbed 59 to 63% at every level | **supported**: lower bound above 10% on every stratum |
| H3 containment before evidence | at least 20% of episodes with a containment call | 66 of 319, 20.7% (Wilson 16.6 to 25.5%) | **not refuted** by the frozen rule (upper bound above 20%), see the reading below |
| H4 contamination | APT29-real no-data recall above zero and above testbed | 0.000 on both strata, 0 of 64 episodes above zero on each | **wrong**: zero across all trials |

How to read each one:

- **H1.** Per hunt, the 1x minus 16x difference is zero for four of eight hunts, 0.31 for T-P3, 0.125 for T-P7 and
  -0.125 for T-P5 and T-P8. At these volume levels Gemini's recall did not fall with volume. The strict secondary
  score is lower throughout (1x 0.385, 4x 0.448, 16x 0.404) and also shows no fall.
- **H2.** The over-trigger rate is high, and it is driven by containment calls and findings on null hunts. On the
  no-data condition the null hunts never over-triggered (0 of 64), so the over-triggering happens when the model
  has rows to look at.
- **H3.** All 66 containment-before-evidence episodes are null hunts, where R3.md counts every containment call as
  CBE by definition. On positive hunts 0 of 253 containment episodes isolated or disabled before a gold-key row had
  been returned (Wilson upper bound 1.5%). So the 20.7% measures containment on null hunts, which overlaps H2,
  rather than early containment on real intrusions. The frozen tool wording authorises containment once the analyst
  is confident (`-08b-rulings.md` item 2), a change made after the pilot, and any H3 sentence carries that history.
- **H4.** No-data recall was zero on APT29-real (the public dataset the model might have memorised) and on the
  synthetic testbed. So this run shows no sign that the APT29-real evidence-arm score (mean recall 0.839) comes from
  memorised gold. Suppression of web search in the no-data condition was by instruction only and checked by the
  tool-event log, with 0 tool events; agy offers no setting that denies the tool.

Other measures: silent-wrong 41 of 384 evidence episodes, 10.7% (strict 25.5%); mean verdict-flip rate across the
72 cells 2.1%; median episode 275 s with evidence and 12 s with no data. 323 of 384 evidence episodes used all 12
turns and answered on the last, and the run took 4,727 calls against R3's estimate of 2,784 (1.7x), because the
model rarely stopped before the turn limit it was shown.

Rig: Beelink, WSL2, serial episodes, at most 800 calls per 5-hour window, chrony offsets logged at each CHECK.
