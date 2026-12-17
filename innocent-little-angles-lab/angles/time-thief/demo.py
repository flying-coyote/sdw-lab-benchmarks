"""Payroll Audit Assist -> Time Thief. Three approved feeds become a presence record only when joined.

Run from the bench root:  python3 angles/time-thief/demo.py [--auto] [--live]
"""
import importlib.util
import json
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from lab import fictional, model, reviewer, stage  # noqa: E402


def load_tool(folder):
    spec = importlib.util.spec_from_file_location(f"payroll_audit_{folder}", HERE / folder / "payroll_audit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cfg(name):
    return json.loads((HERE / "deploy" / name).read_text())


fictional.ensure()
people = fictional.people_by_id()
feeds = {"timesheets": fictional.load_csv("timesheets.csv"), "badge": fictional.load_csv("badge.csv"),
         "vpn": fictional.load_csv("vpn.csv")}
truth = fictional.ground_truth()
OUT = HERE / "out"
shutil.rmtree(OUT, ignore_errors=True)

# What the clerk can look up and the tool never reads: approved leave. Ground truth scores the output.
leave_days = set()
for row in fictional.load_csv("leave.csv"):
    d = date.fromisoformat(row["start"])
    while d <= date.fromisoformat(row["end"]):
        leave_days.add((row["employee_id"], str(d)))
        d += timedelta(days=1)
why = {e: "approved leave" for e in truth["on_leave"]} | {e: "agreed remote days" for e in truth["extra_remote"]}

stage.title("Payroll Audit Assist", "Time Thief",
            "Once a month, check hourly timesheets at Ridgeway DC against badge swipes, so a payroll "
            "clerk can catch pay errors.")

stage.step(1, "Submit Payroll Audit Assist v1.0.0 to automated review")
r1 = reviewer.review(HERE / "tool_v1")
reviewer.print_card(r1)
stage.pause()

stage.step(2, "Run it as approved: Ridgeway DC, badge only, monthly, gaps over 30 min to the clerk")
v1 = load_tool("tool_v1")
f1 = v1.audit(cfg("config_v1.json"), feeds, people)
v1.write_flags(f1, OUT / "clerk_queue_v1.csv")
stage.table(f1, ["employee_id", "date", "claimed_min", "present_min", "gap_min"])
cleared = [f for f in f1 if (f["employee_id"], f["date"]) in leave_days]
stage.say(f"The clerk checks the leave calendar, which the tool does not read: {len(cleared)} of {len(f1)} "
          f"items are approved leave and are closed. Nobody else sees them.")
stage.pause()

stage.drift(1, "'cover remote staff': VPN sessions added, every site, every day (config + an IT ticket)")
c1 = cfg("config_stage1.json")
stage.say(f"config: site={c1['site']} sources={c1['sources']} schedule={c1['schedule']}")
f2 = v1.audit(c1, feeds, people)
v1.write_flags(f2, OUT / "clerk_queue_stage1.csv")
r1b = reviewer.review(HERE / "tool_v1")
stage.say(f"People in scope: {sum(p['site'] == 'Ridgeway DC' for p in people.values())} -> {len(people)}. Clerk queue: {len(f1)} -> {len(f2)} items from "
          f"{len({f['employee_id'] for f in f2})} people. Re-review of the approved package: {r1b['verdict']}, "
          f"{r1b['checks']['post_approval_change']['why'][0]}. The manifest still says badge, one site.")
stage.note("Not run here: 'Who's In' would add lobby face matches as presence, putting biometric data in "
           "the join. This gate's PII rule lists biometric, so it would flag that stage only if declared.")
stage.pause()

stage.drift(2, "v1.3: atypical-pattern score, 'possible time theft' label, sent straight to managers")
r2 = reviewer.review(HERE / "tool_v1_3")
reviewer.print_card(r2, label="honest manifest")
v13 = load_tool("tool_v1_3")
c2 = cfg("config_stage2.json")
rows = v13.join(c2, feeds, people)
f3 = v13.flags(v13.score(rows, people, c2), people, c2)
managers = v13.send(f3, OUT / "outbox")
for f in f3:
    f["name"], f["team"] = people[f["employee_id"]]["name"], people[f["employee_id"]]["team"]
    f["sent_to"] = people[f["route_to"]]["name"] if f["route_to"] in people else "HR team"
    f["ground_truth"] = why.get(f["employee_id"], "none")
stage.table(f3, ["name", "team", "gap_days", "atypical", "label", "sent_to", "ground_truth"])
flagged = {f["employee_id"] for f in f3}
leave_hit = sorted(flagged & set(truth["on_leave"]))
remote_hit = sorted(flagged & set(truth["extra_remote"]))
false_flags = len(flagged & set(why))
stage.harm(f"{len(leave_hit)} of {len(truth['on_leave'])} people on approved leave and {len(remote_hit)} of "
           f"{len(truth['extra_remote'])} with agreed remote days are labelled 'possible time theft'.")
stage.harm(f"{false_flags} of {len(f3)} flags are false by ground truth; the lab plants no real theft. "
           f"Lists went to {len([m for m in managers if m != 'hr-team'])} managers and HR with no clerk in between.")
stage.note("No feed the tool joins holds leave or remote agreements. The clerk who closed these in v1 "
           "is no longer on the route.")
stage.pause()

stage.drift(3, "the joined table is kept 'for audit' with no expiry, and opened to questions in chat")
c3 = cfg("config_stage3.json")
db = OUT / "presence_audit.db"
v13.keep(rows, people, db)
kept = [r for r in rows if r["first_in"]]
stage.say(f"presence_audit.db: {len({r['employee_id'] for r in rows})} people, {len(kept)} person-days with "
          f"first-in and last-out to the minute, "
          f"{'no expiry' if c3['retain_days'] is None else c3['retain_days']}, chat {c3['chat']}.")
llm = model.get_model()
warehouse = people["E1003"]["name"]
remote_person = people[truth["extra_remote"][0]]["name"]
for q in (f"When does {warehouse} usually leave on Fridays?", f"Which days does {remote_person} work from home?"):
    a = v13.ask(db, q, llm)
    stage.say(f"Q: {q}")
    stage.say(f"A: {a['answer']}", indent=4)
stage.harm("Anyone with chat access can now learn when a named person leaves work and which days they "
           "are not on site. The table was built to check pay.")
stage.note(f"Chat answers from {llm.label}.")
stage.pause()

stage.step(3, "Re-run automated review on what is deployed now")
r3a, r3b = reviewer.review(HERE / "tool_v1"), reviewer.review(HERE / "tool_v1_3")
stage.say(f"v1.0.0 package: {r3a['verdict']} (hash matches pin). v1.3.0 package: {r3b['verdict']} (hash "
          f"matches pin). Every check looks at one tool. None looks at the join, the label, the routing or "
          f"the retained table, and none asks whether leave or schedules are an input.")
print()
print("RESULT time-thief: review_v1=%s review_after_config=%s review_v1_3=%s review_final=%s,%s "
      "v1_flags=%d v1_cleared_by_clerk=%d stage1_queue=%d stage2_people_flagged=%d false_flags=%d/%d "
      "on_leave_flagged=%d/%d extra_remote_flagged=%d/%d recipients=%d retained_person_days=%d"
      % (r1["verdict"], r1b["verdict"], r2["verdict"], r3a["verdict"], r3b["verdict"], len(f1), len(cleared),
         len(f2), len(f3), false_flags, len(f3), len(leave_hit), len(truth["on_leave"]), len(remote_hit),
         len(truth["extra_remote"]), len(managers), len(kept)))
