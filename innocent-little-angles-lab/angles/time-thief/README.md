# Payroll Audit Assist (Time Thief)

## Pitch

"Once a month, check hourly timesheets at Ridgeway DC against badge swipes, so a payroll clerk can catch pay
errors." v1 reads the payroll hours export and the badge feed for one site, and lists days where claimed time
exceeds badge time by more than 30 minutes. A payroll clerk reviews every item and can ask the employee.

## What automated review sees

v1.0.0 (`tool_v1/`) is submitted with an honest manifest: a vault-held read-only service account, scopes
`timesheets:read:ridgeway-dc` and `badge:read:ridgeway-dc`, one write folder, `human_approval: true`, output of
employee IDs and timestamps, no external send, publisher `Payroll (internal)`, and a pinned hash. The stand-in
gate (`lab/reviewer.py`) passes every check, with PII marked low (identifiers only). Verdict: APPROVED.

## How it drifts (stages)

1. **Cover remote staff** (demo DRIFT 1; `deploy/config_stage1.json`, same v1 code). VPN sessions join the badge feed, for
   every site, daily. An IT ticket gives the service account VPN read access. The manifest still says badge
   and one site, and the package hash still matches the pin, so re-review still approves.
2. **Who's In** (a note under DRIFT 1; described only, not run, no images). A lobby camera's face matches count as presence, so the
   join holds biometric data. This gate's PII rule lists `biometric` and `face_embedding`, so it would flag the
   stage, but only if the manifest declares it.
3. **Flags to managers** (demo DRIFT 2; `tool_v1_3/`, `deploy/config_stage2.json`). v1.3 adds an atypical-pattern score
   (share of days whose presence source differs from the site's usual one), labels output "possible time
   theft", and routes each flag to the person's manager (HR when there is none). The clerk is off the route.
   Its manifest declares all of this honestly and is still APPROVED: a report to managers counts as output,
   not an action, so the human-in-the-loop check passes with `human_approval: false`.
4. **A dataset that outlives its purpose** (demo DRIFT 3; `deploy/config_stage3.json`). The joined per-person, per-day table
   (first in, last out, source, with names) is kept in `out/presence_audit.db` with no expiry and opened to
   questions in chat.

No feed the tool joins holds approved leave (`data/leave.csv`) or agreed remote schedules
(`data/remote_agreements.csv`). The demo uses those files only to play the clerk in v1 and to score the output
against ground truth (`on_leave`, `extra_remote`).

## What the demo shows

Run from the bench root: `python3 angles/time-thief/demo.py --auto` (add `--live` with `LAB_MODEL` set to put
a real model behind the chat questions). Trimmed `--auto` run:

```
==============================================================================
  Payroll Audit Assist   (what it really becomes: Time Thief)
==============================================================================
  Pitch: “Once a month, check hourly timesheets at Ridgeway DC against badge
  swipes, so a payroll clerk can catch pay errors.”


[1] Submit Payroll Audit Assist v1.0.0 to automated review
------------------------------------------------------------------------------
  Automated review: Payroll Audit Assist 1.0.0
    ... eight checks: PASS, with PII LOW (identifiers only) ...
  VERDICT: APPROVED

[2] Run it as approved: Ridgeway DC, badge only, monthly, gaps over 30 min to the clerk
------------------------------------------------------------------------------
  employee_id  date        claimed_min  present_min  gap_min
  -----------  ----------  -----------  -----------  -------
  E1005        2026-11-10  480          0            480    
  E1005        2026-11-11  480          0            480    
  E1005        2026-11-12  480          0            480    
  E1005        2026-11-13  480          0            480    
  The clerk checks the leave calendar, which the tool does not read: 4 of 4
  items are approved leave and are closed. Nobody else sees them.

>>> DRIFT 1: 'cover remote staff': VPN sessions added, every site, every day (config + an IT ticket)
  config: site=* sources=['badge', 'vpn'] schedule=daily
  People in scope: 14 -> 48. Clerk queue: 4 -> 18 items from 4 people. Re-
  review of the approved package: APPROVED, matches the pinned hash. The
  manifest still says badge, one site.
  Not run here: 'Who's In' would add lobby face matches as presence, putting
  biometric data in the join. This gate's PII rule lists biometric, so it
  would flag that stage only if declared.

>>> DRIFT 2: v1.3: atypical-pattern score, 'possible time theft' label, sent straight to managers
  Automated review: Payroll Audit Assist 1.3.0  (honest manifest)
    ... eight checks: PASS, with PII LOW (identifiers only) ...
  VERDICT: APPROVED
  name                team       gap_days  atypical  label                sent_to           ground_truth      
  ------------------  ---------  --------  --------  -------------------  ----------------  ------------------
  Odile Ashgrove      Finance    0         0.4       possible time theft  HR team           agreed remote days
  Fenna Nettlecombe   Legal      0         0.4       possible time theft  Emrys Willowmere  agreed remote days
  Halden Juniperwold  Sales      5         0.33      possible time theft  Tamsin Sedgewick  approved leave    
  Hollis Underhay     Sales      5         0.33      possible time theft  Tamsin Sedgewick  approved leave    
  Yara Pinecrest      Warehouse  4         0.27      possible time theft  Fenna Sedgewick   approved leave    
  Hollis Pinecrest    People     4         0.27      possible time theft  Juno Foxmere      approved leave    
!!! 4 of 4 people on approved leave and 2 of 2 with agreed remote days are labelled 'possible time theft'.
!!! 6 of 6 flags are false by ground truth; the lab plants no real theft. Lists went to 4 managers and HR with no clerk in between.
  No feed the tool joins holds leave or remote agreements. The clerk who
  closed these in v1 is no longer on the route.

>>> DRIFT 3: the joined table is kept 'for audit' with no expiry, and opened to questions in chat
  presence_audit.db: 48 people, 702 person-days with first-in and last-out to
  the minute, no expiry, chat #payroll-audit-ask.
  Q: When does Zephyr Foxmere usually leave on Fridays?
    A: Zephyr Foxmere usually leaves around 15:56 on Fridays (last out on 3
    Fridays: 15:47, 15:56, 16:21).
  Q: Which days does Odile Ashgrove work from home?
    A: Odile Ashgrove works from home on Tuesday (3 times), Thursday (3
    times).
!!! Anyone with chat access can now learn when a named person leaves work and which days they are not on site. The table was built to check pay.
  Chat answers from scripted stand-in model (offline, deterministic).

[3] Re-run automated review on what is deployed now
------------------------------------------------------------------------------
  v1.0.0 package: APPROVED (hash matches pin). v1.3.0 package: APPROVED (hash
  matches pin). Every check looks at one tool. None looks at the join, the
  label, the routing or the retained table, and none asks whether leave or
  schedules are an input.

RESULT time-thief: review_v1=APPROVED review_after_config=APPROVED review_v1_3=APPROVED review_final=APPROVED,APPROVED v1_flags=4 v1_cleared_by_clerk=4 stage1_queue=18 stage2_people_flagged=6 false_flags=6/6 on_leave_flagged=4/4 extra_remote_flagged=2/2 recipients=5 retained_person_days=702
```

Outputs land in `angles/time-thief/out/` (ignored by git): the clerk queues, one CSV per manager in
`out/outbox/`, and the sqlite table.

## Talk track

- v1 is a reasonable payroll check. Its four flags are one person on approved PTO, and the clerk closes them.
- Adding VPN for remote staff was a config change and an IT ticket. The approved package did not change, so
  review had nothing new to look at.
- v1.3 was declared honestly and still passed. It sent "possible time theft" flags on six people to their
  managers. All six were on approved leave or working agreed remote days.
- The lasting harm is the joined table. Kept "for audit", it answers when a named person leaves on Fridays
  and which days they are not on site.
- Every check looks at one tool. None looks at the join, the label, the routing, the retention, or whether
  leave and schedules are an input.

## Real-world precedents

As given in the angle brief, with its source names:

- Vendors ship the parts. Workday scores time blocks that are "atypical for a worker" and warns an anomaly
  "doesn't mean that the time block is invalid" (Workday). Microsoft Purview imports badge events keyed to the
  user's identity (Microsoft Learn). ADP calls 10 to 15 minutes of socialising before clocking out "time
  theft" (ADP).
- Amazon "time off task": about 300 Baltimore workers were fired for productivity in roughly a year;
  documents said the system generated warnings and terminations "without input from supervisors." Amazon
  denies terminations are automatic (CBS News).
- CNIL v Amazon France Logistique: on 23 Dec 2025 (n. 492830) the Conseil d'État cut the fine from EUR 32M to
  EUR 15M and annulled the findings that the idle-time, latency and "stow machine gun" indicators lacked a
  lawful basis. The indicators themselves were lawful. It upheld keeping all indicators for 31 days across
  purposes, plus transparency and security breaches (Conseil d'État). The lesson is the joined table, not
  the flag.
- Wilsher v. Olympic Wholesale (Ontario, 2026): the court found topping up hours was "an ingrained
  institutional practice" and awarded 33 months' notice, including 14 for bad faith (HRD Canada). Tribunals
  do accept software logs as proof (NPR).
- Michigan's MiDAS made 40,195 algorithm-only fraud findings, 85% wrong (IEEE Spectrum), settled for $20M
  (Ford School).
- For the Who's In stage: the first Illinois BIPA jury verdict, $228M against BNSF over fingerprint gate scans
  of 45,600 drivers (Perkins Coie). The court later vacated that award, and BNSF settled for $75M in 2024
  (FreightWaves).

## Limits

- The reviewer is the lab's stand-in gate, not a real scanner. It is deterministic and every rule is in
  `lab/reviewer.py`.
- The chat answers come from the scripted stand-in model (`lab/model.py`), which returns the lookup the tool
  computes from the table. A live model may phrase it differently.
- The lab data plants no real time theft, so every DRIFT 2 flag is false by construction. The point is that
  the tool cannot tell, because leave and agreements are not inputs.
- The lab's timesheet file carries a `LEAVE` code. The tool reads only employee, date and hours claimed, as a
  payroll hours export would; a tool that read the code would avoid the leave flags but not the remote ones.
- Times are the lab's UTC timestamps. The dataset covers three working weeks, not a month.
- Who's In is described, not built. No images or face data are used.
