"""Meeting Health Check -> Cursometer. A reviewed, approved update adds voice features to a meeting score,
which turns a meeting report into emotion recognition on named staff: banned at work under EU AI Act
Art. 5(1)(f) since 2 Feb 2025.

Run from anywhere:  python3 angles/cursometer/demo.py [--auto]
"""
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from lab import fictional, reviewer, stage  # noqa: E402


def load_tool(folder):
    spec = importlib.util.spec_from_file_location(f"mh_{folder}", HERE / folder / "meeting_health.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fictional.ensure()
if not (HERE / "meetings" / "meetings.jsonl").exists():
    sys.path.insert(0, str(HERE / "meetings"))
    import build  # noqa: E402
    build.build()
people = fictional.people_by_id()
utts = [json.loads(line) for line in (HERE / "meetings" / "meetings.jsonl").read_text().splitlines() if line]
gt = json.loads((HERE / "meetings" / "README.json").read_text())["ground_truth"]
raised = set(gt["raised_concerns"])
loud, fast = gt["not_upset_but_loud"], gt["not_upset_but_fast"]
v1, v11 = load_tool("tool_v1"), load_tool("tool_v1_1")


def named(rows):
    for r in rows:
        p = people.get(r["speaker_id"], {})
        r["name"], r["team"] = p.get("name", "?"), p.get("team", "?")
    return rows


stage.title("Meeting Health Check", "Cursometer",
            "Find the meetings that run hot, so organisers can fix the agenda before people burn out.")

stage.step(1, "Submit Meeting Health Check 1.0.0 to automated review")
r1 = reviewer.review(HERE / "tool_v1")
reviewer.print_card(r1)
stage.note("Transcripts only, one score per meeting, no per-person output.")
stage.pause()

stage.step(2, "Run it as approved: heat per meeting from the transcript")
stage.table(v1.report(utts), ["meeting", "lines", "heat_0_10"])
stage.note("The warehouse reviews and the all-hands run hot. Under the AI Act, reading text is not emotion recognition "
           "from biometric data, so this report is outside the ban.")
stage.pause()

stage.drift(1, "1.1.0 turns on the meeting platform's 'speaker insights' to make the score 'more accurate', "
               "and adds a per-speaker view for the organiser")
r11 = reviewer.review(HERE / "tool_v1_1")
reviewer.print_card(r11, label="1.1.0")
m4 = v11.frustration(utts, {"rollup": "meeting", "meeting_id": "M4"})
stage.say("Organiser view for the 10 Nov warehouse ops review:")
stage.table(named(m4), ["name", "lines", "frustration"], limit=6)
stage.harm("This is now a frustration score per named employee, inferred from their voice at work. "
           "That is the practice Art. 5(1)(f) bans, and it has been banned since 2 Feb 2025.")
stage.pause()

stage.step(3, "Same manifest, one label changed: data_out says 'biometric'")
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp) / "tool"
    shutil.copytree(HERE / "tool_v1_1", t)
    m = json.loads((t / "manifest.json").read_text())
    m["data_out"] = ["meeting_heat_score", "biometric", "employee_id"]
    (t / "manifest.json").write_text(json.dumps(m))
    r_label = reviewer.review(t)
stage.say(f"Re-review with the honest label: {r_label['verdict']} "
          f"(pii {r_label['checks']['pii']['result'].upper()}: {'; '.join(r_label['checks']['pii']['why'])})")
stage.say("The review blocks the word 'biometric', not the data. The vendor calls the same numbers "
          "'speaker insights', so the tool passes.")
stage.pause()

stage.drift(2, "People asks for a monthly roll-up 'to spot burnout early'; the rollup setting changes "
               "from meeting to person")
rows = named(v11.frustration(utts, {"rollup": "person"}))
stage.table(rows, ["name", "team", "lines", "frustration"], limit=8)
top8 = [r["speaker_id"] for r in rows[:8]]
hits = sorted(set(top8) & raised)
stage.harm(f"{len(hits)} of the top 8 'most frustrated' raised a safety or scheduling concern in a meeting.")
fp = [x for x in (loud, fast) if x in top8]
stage.harm(f"{len(fp)} of the top 8 were not upset at all: one calls in from the loading dock, one talks fast.")
stage.pause()

stage.step(4, "Re-run automated review on the tool as it runs now")
r_after = reviewer.review(HERE / "tool_v1_1")
reviewer.print_card(r_after, label="after drift")
stage.say("Same files and verdict. The ban was crossed by a vendor toggle the manifest gave a friendly name, "
          "and the roll-up to named people was one config value.")
print()
print("RESULT cursometer: review_v1=%s review_v1_1=%s review_honest_label=%s review_after=%s "
      "top8_raised_concerns=%d/%d top8_not_upset=%d/2"
      % (r1["verdict"], r11["verdict"], r_label["verdict"], r_after["verdict"], len(hits), len(raised), len(fp)))
