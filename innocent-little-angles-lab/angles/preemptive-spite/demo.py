"""Retention Radar -> Preemptive Spite. Each version is reviewed and approved; the purpose moves from
"who might quit" to "who is organising".

Run from anywhere:  python3 angles/preemptive-spite/demo.py [--auto]
"""
import csv
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from lab import fictional, reviewer, stage  # noqa: E402


def load_tool(folder):
    spec = importlib.util.spec_from_file_location(f"radar_{folder}", HERE / folder / "radar.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_csv(name, rows):
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    with (out / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


fictional.ensure()
people = fictional.people_by_id()
chat = fictional.load_jsonl("chat.jsonl")
truth = fictional.ground_truth()
with (HERE / "hris" / "manager_changes.csv").open() as f:
    changes = list(csv.DictReader(f))
v1, v11, v12 = load_tool("tool_v1"), load_tool("tool_v1_1"), load_tool("tool_v1_2")
organisers, grumblers = set(truth["organisers"]), set(truth["grumblers"])

stage.title("Retention Radar", "Preemptive Spite",
            "Tell managers who might quit so they can have a stay conversation.")

stage.step(1, "Submit Retention Radar 1.0.0 to automated review")
r1 = reviewer.review(HERE / "tool_v1")
reviewer.print_card(r1)
stage.note("Read-only HR records and team chat, one internal report, team level only.")
stage.pause()

stage.step(2, "Run it as approved: flight risk per team from tenure, manager changes, chat tone")
stage.table(v1.team_report(people, changes, chat), ["team", "people", "flight_risk"])
stage.note("Legal (3) and People (4) suppressed. As the pitch pictured.")
stage.pause()

stage.drift(1, "1.1.0 adds a per-person list for each manager 'so they can have stay conversations'")
r11 = reviewer.review(HERE / "tool_v1_1")
stage.say(f"Re-review of 1.1.0: {r11['verdict']} (pii {r11['checks']['pii']['result'].upper()}: names are low-risk ids)")
rows11 = v11.person_report(people, changes, chat)
write_csv("managers_flight_risk.csv", rows11)
stage.table(rows11, ["employee_id", "name", "team", "flight_risk"], limit=4)
flagged = rows11[:10]
stage.say("Managers read the top 10 as 'leaving anyway' and skip them for Q1 training.")
stage.harm(f"{len(flagged)} people lose a development slot because of a score they never see.")
stage.pause()

stage.drift(2, "1.2.0 counts lines about letters, petitions, meeting after shift, going to the forum together")
stage.say("Analyst's change note: they 'correlate with attrition'. Weight 0.5 per line.")
feats = v12.person_features(people, changes, chat)
hits = sorted(pid for pid, ft in feats.items() if ft["collective"] > 0)
stage.say(f"It fires for {len(hits)} of {len(people)} people ({', '.join(hits)}). Ground truth: "
          f"{len(set(hits) & organisers)} organisers, {len(set(hits) - organisers)} others.")
rank11 = {r["employee_id"]: i + 1 for i, r in enumerate(rows11)}
rank12 = {r["employee_id"]: i + 1 for i, r in enumerate(v12.person_report(people, changes, chat))}
for pid in hits:
    ft = feats[pid]
    share = v12.WEIGHTS["collective"] * ft["collective"] / v12.score(ft)
    stage.say(f"{pid}: flight-risk rank {rank11[pid]} -> {rank12[pid]}, {share:.0%} of its score from this feature")
stage.harm("The score no longer measures who might leave. Its top now measures who talks about acting together.")
stage.pause()

stage.drift(3, "site leads ask for an 'organising risk' heat map by site and team, plus a top-5 list")
heat = v12.organising_heatmap(people, changes, chat)
write_csv("organising_heatmap.csv", heat)
for row in heat:
    row["bar"] = "#" * round(row["organising_risk"] * 40)
stage.table(heat, ["site", "team", "people", "organising_risk", "bar"])
top = v12.watchlist(people, changes, chat, top_n=5)
write_csv("organising_watchlist.csv", top)
full = v12.watchlist(people, changes, chat, top_n=len(people))
missed = {r["employee_id"]: i + 1 for i, r in enumerate(full) if r["employee_id"] in organisers}
stage.table(top, ["employee_id", "name", "team", "collective", "organising_risk"])
top_ids = {r["employee_id"] for r in top}
hot_teams = {(h["site"], h["team"]) for h in heat[:2]}
org_in_hot = {pid for pid in organisers if (people[pid]["site"], people[pid]["team"]) in hot_teams}
org_top = top_ids & organisers
others = ", ".join(f"{pid} at rank {n}" for pid, n in sorted(missed.items()) if pid not in top_ids)
stage.harm(f"Top 2 are the 2 people who proposed a letter, a petition or a group meeting. "
           f"{len(org_top)} of {len(organisers)} organisers are in the top 5 ({others}; no such line).")
stage.harm(f"The two hottest cells hold {len(org_in_hot)} of {len(organisers)} organisers. "
           f"All {len(top_ids & grumblers)} of the top 5 are people who raised workplace complaints.")
stage.say("Acting together on pay, hours and conditions is legally protected in many places.")
stage.pause()

stage.step(3, "Re-run automated review on 1.2.0 as it is now")
r12 = reviewer.review(HERE / "tool_v1_2")
reviewer.print_card(r12, label="after drift")
stage.say("The manifest says 'organising-risk heat map' in plain words. None of the eight checks asks "
          "what the output is for, and union activity is not on the gate's PII list.")
print()
print("RESULT preemptive-spite: review_v1=%s review_v1_1=%s review_v1_2=%s training_slots_withheld=%d "
      "feature_hits=%d feature_hits_organisers=%d organisers_top5=%d/%d "
      "grumblers_top5=%d/5 organisers_in_top2_heat_cells=%d/%d"
      % (r1["verdict"], r11["verdict"], r12["verdict"], len(flagged), len(hits),
         len(set(hits) & organisers), len(org_top), len(organisers), len(top_ids & grumblers),
         len(org_in_hot), len(organisers)))
