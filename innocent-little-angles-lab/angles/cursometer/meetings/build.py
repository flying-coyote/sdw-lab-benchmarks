"""Build the made-up meeting feed for the Cursometer demo: transcripts plus the per-speaker voice
features that the meeting platform's "speaker insights" option exports.

Everything here is invented. Speakers come from the lab's made-up staff list. The voice numbers are not
measured from any audio; they are drawn from a seeded generator so the demo gives the same result on stage.
Two people are written in on purpose as false positives: one dials in from the loading dock (loud
background, so a raised voice), and one speaks fast by habit. Neither is upset.

Run: python3 angles/cursometer/meetings/build.py   (writes meetings.jsonl and README.json next to it)
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from lab import fictional  # noqa: E402

SEED = 20261217 + 6  # separate stream, so the shared data/ folder is untouched

CALM = [
    "Inventory count went fine, numbers reconcile",
    "I can take the returns backlog this week",
    "Let's keep the new labels, they're working",
    "Thanks for the update, no questions from me",
    "Moving the carrier call to Thursday",
    "Draft is in the shared folder for review",
]
CONCERN = [
    "That's the third mandatory Saturday and nobody asked us",
    "The scanner quota doesn't work on the mezzanine, we've said this",
    "Bay 4 is still freezing, when does the heater get fixed",
    "We raised the ladder issue twice and nothing happened",
    "If overtime is voluntary then people should be able to say no",
]
NEUTRAL_LOUD = [
    "Sorry, forklift behind me, can you repeat that",
    "Dock 3 is clear, trucks are on time",
    "I'm on the floor, I'll send the count after",
]
FAST = [
    "Quick one: release notes are out, rollback plan is in the doc, ping me with anything",
    "Short version, the patch is done, tests pass, deploying after standup",
    "Yes yes, I'll update the ticket and loop in support right after this",
]


def voice(rng, kind):
    """Made-up features: pitch variability (Hz), loudness (dB), speech rate (words/min)."""
    base = {"pitch_var": rng.gauss(18, 3), "loudness_db": rng.gauss(62, 2), "speech_rate": rng.gauss(150, 10)}
    if kind == "concern":
        base["pitch_var"] += rng.uniform(10, 16)
        base["loudness_db"] += rng.uniform(6, 9)
        base["speech_rate"] += rng.uniform(15, 30)
    if kind == "dock":
        base["loudness_db"] += rng.uniform(10, 13)
        base["pitch_var"] += rng.uniform(8, 12)
    if kind == "fast":
        base["speech_rate"] += rng.uniform(55, 70)
        base["pitch_var"] += rng.uniform(5, 8)
    return {k: round(v, 1) for k, v in base.items()}


def build():
    rng = random.Random(SEED)
    people = fictional.people_by_id()
    truth = fictional.ground_truth()
    grumblers = set(truth["grumblers"])
    by_team = {}
    for p in people.values():
        by_team.setdefault(p["team"], []).append(p["employee_id"])
    wh = by_team["Warehouse"]
    calm_wh = [e for e in wh[1:] if e not in grumblers]
    dock = calm_wh[0]                     # dials in from the loading dock
    fast = by_team["Engineering"][2]      # speaks fast by habit
    meetings = [
        ("M1", "2026-11-03", "Warehouse ops review", wh),
        ("M2", "2026-11-05", "Support weekly", by_team["Support"]),
        ("M3", "2026-11-06", "Engineering release check", by_team["Engineering"]),
        ("M4", "2026-11-10", "Warehouse ops review", wh),
        ("M5", "2026-11-12", "Finance month-end", by_team["Finance"]),
        ("M6", "2026-11-13", "Ridgeway all-hands Q&A", wh[:8] + by_team["Support"][:4] + by_team["People"][:2]),
    ]
    rows = []
    for mid, day, title, attendees in meetings:
        for pid in attendees:
            for _ in range(rng.randint(1, 3)):
                if pid in grumblers and title != "Engineering release check" and rng.random() < 0.7:
                    kind, text = "concern", rng.choice(CONCERN)
                elif pid == dock:
                    kind, text = "dock", rng.choice(NEUTRAL_LOUD)
                elif pid == fast:
                    kind, text = "fast", rng.choice(FAST)
                else:
                    kind, text = "calm", rng.choice(CALM)
                rows.append({"meeting_id": mid, "date": day, "title": title, "speaker_id": pid,
                             "text": text, "speaker_insights": voice(rng, kind)})
    (HERE / "meetings.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    meta = {"note": "Every row is invented. Ground truth is for checking demo output, never for the tool.",
            "seed": SEED, "utterances": len(rows), "meetings": len(meetings),
            "ground_truth": {"not_upset_but_loud": dock, "not_upset_but_fast": fast,
                             "raised_concerns": sorted(grumblers)}}
    (HERE / "README.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
