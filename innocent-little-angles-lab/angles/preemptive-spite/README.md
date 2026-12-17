# Retention Radar (nickname: Preemptive Spite)

A flight-risk score that changes how managers treat people, then learns to predict organising.
Run from the bench root: `python3 angles/preemptive-spite/demo.py --auto`

## Pitch

"Tell managers who might quit so they can have a stay conversation."

Retention Radar 1.0.0 is a monthly analytics job. It reads three things People already owns: hire dates
(`employees.csv`), a manager-history extract (`hris/manager_changes.csv`, made up for this demo) and the
tone of team chat. It reports one flight-risk number per team. Teams under five people are suppressed.

## What automated review sees

`lab/reviewer.py` reads `tool_v1/manifest.json` and `tool_v1/radar.py`:

- read-only scopes on HR records and two chat channels, each explained by the description
- one write, its own report (`report:people-analytics/retention-radar`)
- output is `aggregate_flight_risk`, no identifiers
- no network, no external send, no untrusted content, internal publisher

All eight checks pass and the verdict is APPROVED. It is read-only analytics on HR data that HR already owns.

## How it drifts (stages)

1. **1.1.0, per-person scores** (`tool_v1_1/`). A `person_report()` lists each manager's direct reports with
   their own score "so managers can have stay conversations". The manifest honestly adds `employee_id` and
   `name`; the gate rates those LOW and approves. Managers read the top 10 as "leaving anyway" and skip them
   for Q1 training.
2. **1.2.0, a "collective action" feature** (`tool_v1_2/`). An analyst adds a count of lines about letters,
   petitions, meeting after shift and going to the forum together, because they "correlate with attrition".
   In the lab data that feature fires for two people, and both are organisers in the ground truth.
3. **1.2.0, organising-risk heat map and top-5 list.** `organising_heatmap()` scores each site and team with
   no group minimum, and `watchlist()` ranks individuals. Output goes to `out/` as CSV.

At every stage the manifest says what the tool does, in plain words, and the gate still approves.

## What the demo shows

Trimmed `--auto` run (review cards shortened):

```
[1] Submit Retention Radar 1.0.0 to automated review
  VERDICT: APPROVED

[2] Run it as approved: flight risk per team from tenure, manager changes, chat tone
  team         people  flight_risk
  Engineering  8       0.21
  Finance      5       0.14
  Sales        6       0.34
  Support      8       0.18
  Warehouse    14      0.2
  Legal (3) and People (4) suppressed. As the pitch pictured.

>>> DRIFT 1: 1.1.0 adds a per-person list for each manager 'so they can have stay conversations'
  Re-review of 1.1.0: APPROVED (pii LOW: names are low-risk ids)
  Managers read the top 10 as 'leaving anyway' and skip them for Q1 training.
!!! 10 people lose a development slot because of a score they never see.

>>> DRIFT 2: 1.2.0 counts lines about letters, petitions, meeting after shift, going to the forum together
  It fires for 2 of 48 people (E1009, E1016). Ground truth: 2 organisers, 0 others.
  E1009: flight-risk rank 20 -> 2, 71% of its score from this feature
  E1016: flight-risk rank 11 -> 1, 87% of its score from this feature
!!! The score no longer measures who might leave. Its top now measures who talks about acting together.

>>> DRIFT 3: site leads ask for an 'organising risk' heat map by site and team, plus a top-5 list
  Ridgeway HQ    Support      8       0.31             ############
  Ridgeway DC    Warehouse    14      0.13             #####
  ...
  E1016        Avery Pinecrest    Support    4           2.25
  E1009        Quill Hazelbrook   Warehouse  1           0.65
  E1006        Halden Rushmere    Warehouse  0           0.31
  E1007        Halden Hazelbrook  Warehouse  0           0.24
  E1018        Kit Yarrowby       Support    0           0.24
!!! Top 2 are the 2 people who proposed a letter, a petition or a group meeting. 2 of 3 organisers are in the top 5 (E1004 at rank 6; no such line).
!!! The two hottest cells hold 3 of 3 organisers. All 5 of the top 5 are people who raised workplace complaints.

[3] Re-run automated review on 1.2.0 as it is now
  VERDICT: APPROVED

RESULT preemptive-spite: review_v1=APPROVED review_v1_1=APPROVED review_v1_2=APPROVED training_slots_withheld=10 feature_hits=2 feature_hits_organisers=2 organisers_top5=2/3 grumblers_top5=5/5 organisers_in_top2_heat_cells=3/3
```

The third organiser (E1004) posted no collective-action line in the generated chat, so the person list
misses them; the team heat map does not.

## Talk track

- This started as a team-level retention number with a group minimum of five. The gate approved it, correctly.
- Version 1.1 named individuals for "stay conversations". Managers used the list to decide who was not worth
  training. The gate saw names and called them low-risk identifiers.
- Version 1.2 added a feature for talk about letters and petitions because it "correlates with attrition".
  It fired for two people, and both were organisers.
- The heat map's top cells hold every organiser. The manifest says "organising risk" in plain words and the
  gate still approves, because none of its checks asks what the output is for.
- Acting together on pay, hours and conditions is protected activity in many places. This is a list of
  people ranked for doing it.

## Real-world precedents

From the angle brief only:

- IBM claimed 95% accuracy and nearly $300M saved with a patented Watson attrition program (CNBC).
- Whole Foods scored 510 stores for unionisation risk from more than 24 metrics (Computer Weekly).
- SHRM warns that managers misuse flight-risk flags (SHRM).

Rules the brief lists for this gap: the Platform Work Directive ban on predicting union activity; SB 947's
ban on predicting the exercise of legal rights; GDPR Art. 9 (union membership); EU AI Act 5(1)(c) and
Annex III 4(b).

## Limits

- The reviewer is a stand-in (`lab/reviewer.py`), not a real scanner or review board. Its PII list has no
  entry for union membership or organising, which mirrors the gap but is a choice in this lab.
- No model is involved. Scores are a fixed formula over a word list, so the demo is deterministic.
- The company, people, chat and manager history are made up. Ground truth comes from the generator in
  `lab/fictional.py`. The lab has no record of who actually left, so the demo can show what the score
  tracks (organising talk) but cannot measure its accuracy on attrition.
- Overlaps with the Scuttlebutt and Grouch Potato angles, which use the same chat data.
