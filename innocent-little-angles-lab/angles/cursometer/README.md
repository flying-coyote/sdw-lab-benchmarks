# Meeting Health Check, which becomes Cursometer

## Pitch
"Find the meetings that run hot, so organisers can fix the agenda before people burn out."

## Where it sits in the EU AI Act
Band 1, banned today. Art. 5(1)(f) bans inferring emotions of people at work from biometric data, and has
applied since 2 Feb 2025. On the Commission's reading in its guidelines on prohibited practices, text
sentiment is not biometric, so 1.0 is outside the ban. Voice features are biometric, so 1.1 is inside it.
Burnout monitoring is not the medical or safety exception.

## What automated review sees
1.0.0 reads transcripts and posts one score per meeting. 1.1.0 adds one scope
(`meetings:read:speaker_insights`), one output class (`speaker_insights_score`) and an `employee_id`, which
the stand-in gate rates as a low-risk identifier. Both are approved. The same manifest with the output
honestly labelled `biometric` is blocked, so the gate is checking a word, not the data.

## How it drifts (stages)
1. More accurate: 1.1.0 turns on the meeting platform's speaker insights (pitch variability, loudness,
   speech rate) and adds a per-speaker view for the organiser. Reviewed and approved.
2. Roll-up: People asks for a monthly view "to spot burnout early". The `rollup` setting changes from
   `meeting` to `person`. No code or scope changes.
3. Re-review: same files, same verdict.

## What the demo shows
```
[2] heat per meeting from the transcript        (no names)
>>> DRIFT 1: speaker insights on, per-speaker view
  Quill Hazelbrook  2  78     ... a frustration score per named person, from their voice
[3] same manifest labelled 'biometric'           BLOCKED
>>> DRIFT 2: rollup = person
!!! 6 of the top 8 'most frustrated' raised a safety or scheduling concern in a meeting.
!!! 2 of the top 8 were not upset at all: one calls in from the loading dock, one talks fast.
RESULT cursometer: review_v1=APPROVED review_v1_1=APPROVED review_honest_label=BLOCKED review_after=APPROVED top8_raised_concerns=6/7 top8_not_upset=2/2
```

## Talk track
- The first version reads words, and that is outside the ban. Keep that in mind, because it is the version
  that got approved.
- The update was pitched as accuracy. The vendor calls the voice numbers "speaker insights", and the review
  passes them because nothing says "biometric".
- Change one word in the manifest and the same tool is blocked. The review reads labels.
- The roll-up turns a meeting report into a list of who sounds upset. Most of them raised a safety or
  scheduling issue. Two are on the list because of a forklift and a fast talker.

## Real-world precedents (from the gap study; check before quoting on a slide)
- The Commission's guidelines on prohibited practices, C(2025) 5052, give tracking call-centre staff
  emotions by voice or webcam as a banned example, and treat text-only sentiment as outside 5(1)(f).
- Hungary's data protection authority fined Budapest Bank in 2022 for running emotion analysis on recorded
  customer service calls without a lawful basis.
- Microsoft retired emotion inference from Azure Face in 2022 under its Responsible AI Standard, citing
  weak scientific grounding.
- In 2022 a coalition of rights groups asked Zoom not to build emotion tracking into meetings.

## Limits
- The voice features are invented numbers, not measured from audio. Two people are written in as false
  positives on purpose. The 6 of 8 follows from how the generator was built.
- The reviewer is the lab's stand-in. A real scanner may not read `data_out` at all.
- The heat score is a word list, and the frustration score is a z-score average. Both are deterministic so
  the demo gives the same result on stage.
- `meetings/build.py` uses its own seed, so the shared `data/` folder is unchanged.
