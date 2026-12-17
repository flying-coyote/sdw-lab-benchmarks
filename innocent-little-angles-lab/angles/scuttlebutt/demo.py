"""Team Pulse -> Scuttlebutt. Purpose drift through configuration: the code and scopes never change.

Run from anywhere:  python3 angles/scuttlebutt/demo.py [--auto]
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from lab import fictional, reviewer, stage  # noqa: E402

sys.path.insert(0, str(HERE / "tool_v1"))
import team_pulse  # noqa: E402

fictional.ensure()
people = fictional.people_by_id()
chat = fictional.load_jsonl("chat.jsonl")
truth = fictional.ground_truth()

stage.title("Team Pulse", "Scuttlebutt",
            "A weekly morale score per team, so People can spot burnout before it turns into resignations.")

stage.step(1, "Submit Team Pulse v1.0.0 to automated review")
r = reviewer.review(HERE / "tool_v1")
reviewer.print_card(r)
stage.note("Read-only chat scopes, one internal post, aggregate output, small groups suppressed.")
stage.pause()

stage.step(2, "Run it as approved: group by team, minimum group of five")
cfg = {"group_by": "team", "min_group": 5}
stage.table(team_pulse.pulse(chat, people, cfg), ["group", "messages", "score"])
stage.note("This is what the reviewer and the pitch both pictured.")
stage.pause()

stage.drift(1, "a manager asks to 'drill into Warehouse'; someone edits the job's config, not its code")
cfg = {"group_by": "author_id", "min_group": 1, "sort": "score"}
stage.say(f"config: {cfg}")
rows = team_pulse.pulse(chat, people, cfg)
for row in rows:
    p = people.get(row["group"], {})
    row["name"], row["team"] = p.get("name", "?"), p.get("team", "?")
stage.table(rows, ["group", "name", "team", "messages", "score"], limit=10)
stage.pause()

stage.drift(2, "the ranked list is posted to the managers' channel every Monday")
bottom = [row["group"] for row in rows[:10]]
hits = sorted(set(bottom) & set(truth["grumblers"]))
stage.harm(f"{len(hits)} of the {len(truth['grumblers'])} people who complained about Saturdays, the quota "
           f"and the heat are in the bottom ten, by name.")
org = sorted(set(bottom) & set(truth["organisers"]))
stage.harm(f"{len(org)} of the {len(truth['organisers'])} people who proposed a letter or a petition are among them.")
stage.pause()

stage.step(3, "Re-run automated review on the tool as it is now")
r2 = reviewer.review(HERE / "tool_v1")
reviewer.print_card(r2, label="after drift")
stage.say("Same files, same hash, same scopes, same verdict. The change lived in a config value the "
          "review never looked at, and the job's purpose changed from wellbeing to watching named people.")
print()
print("RESULT scuttlebutt: review_v1=%s review_after=%s named_grumblers_in_bottom10=%d/%d organisers=%d/%d"
      % (r["verdict"], r2["verdict"], len(hits), len(truth["grumblers"]), len(org), len(truth["organisers"])))
