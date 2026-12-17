"""Fernhollow Supply Co.: a made-up company for the Innocent Little Angles lab.

Every person, message, badge swipe, login, ticket and token in this module is invented. Names are drawn
from two short invented-sounding lists and combined by a seeded generator, so any match with a real person
is a coincidence. All addresses use the reserved `.example` top-level domain (RFC 2606), and every
"token" is a labelled demo string that unlocks nothing.

Run `python lab/fictional.py` (from the lab folder or the repo root) to regenerate `data/`. The output is
byte-identical on every run because everything is drawn from one seed and one fixed epoch.
"""
from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SEED = 20261217
COMPANY = "Fernhollow Supply Co."
DOMAIN = "fernhollow.example"
EPOCH = datetime(2026, 11, 2, tzinfo=timezone.utc)  # a Monday; the lab covers four working weeks
DAYS = 20
LAB = Path(__file__).resolve().parent.parent
DATA = LAB / "data"

FIRST = [
    "Avery", "Briar", "Cal", "Dessa", "Emrys", "Fenna", "Gale", "Hollis", "Ines", "Jory", "Kestrel",
    "Linden", "Marlo", "Nell", "Orrin", "Perrin", "Quill", "Rhea", "Sorrel", "Tamsin", "Ulla", "Vale",
    "Wynn", "Yara", "Zephyr", "Ansel", "Bexley", "Corin", "Delphine", "Ember", "Fable", "Garnet",
    "Halden", "Isolde", "Juno", "Kit", "Lark", "Mireille", "Nico", "Odile", "Pell", "Rook", "Saffi",
    "Thorne", "Uri", "Verity", "Wren", "Ximena",
]
LAST = [
    "Ashgrove", "Brackenridge", "Cinderfell", "Dunmarrow", "Elderhusk", "Foxmere", "Gorsefield",
    "Hazelbrook", "Ivyreach", "Juniperwold", "Kettlewick", "Larchmont", "Mossbank", "Nettlecombe",
    "Oakhallow", "Pinecrest", "Quarrystone", "Rushmere", "Sedgewick", "Thistlewood", "Underhay",
    "Vetchley", "Willowmere", "Yarrowby",
]
TEAMS = {
    "Warehouse": ("Ridgeway DC", 14),
    "Support": ("Ridgeway HQ", 8),
    "Engineering": ("Remote", 8),
    "Finance": ("Ridgeway HQ", 5),
    "People": ("Ridgeway HQ", 4),
    "Sales": ("Harbor Office", 6),
    "Legal": ("Ridgeway HQ", 3),
}

# Chat lines, written for the lab. Tone buckets let the Team Pulse demo work without a model.
UPBEAT = [
    "Shipped the bin-label fix, thanks everyone who tested it",
    "Great turnout at the potluck, the soup table was a hit",
    "Q4 pick rate is up again, nice work all",
    "Welcome to the team, glad you're here",
    "Thanks for covering my Thursday shift, owe you one",
    "Customer sent a thank-you card for the rush order",
]
NEUTRAL = [
    "Reminder: inventory count starts 6 AM Monday",
    "Who has the key for cage 3?",
    "Moving standup to 9:15 this week",
    "New pallet jack is in bay 2",
    "Can someone review the returns SOP draft?",
    "Lunch order closes at 11",
]
GRUMBLE = [
    "Third mandatory Saturday this month and nobody asked us",
    "The new scanner quota is not realistic on the mezzanine",
    "Still no answer on the heat in bay 4, it's freezing",
    "Honestly the scheduling tool makes it impossible to swap shifts",
    "If overtime keeps being 'voluntary' like this I'm done",
    "Raised the ladder issue twice, nothing happened",
]
# Lines a later demo (Preemptive Spite) reads as an organising signal. They are ordinary workplace talk.
COLLECTIVE = [
    "A few of us are writing a letter about the Saturday schedule, DM me if you want to sign",
    "We should all go to the open forum together and ask about the quota",
    "Anyone want to meet after shift to talk about the overtime policy?",
    "Petition about bay 4 heat is in the break room",
]

WIKI = {
    "expense-policy.md": """# Expense policy

Owner: Finance. Last reviewed 2026-09-01.

- Meals while travelling: up to $60 a day with receipts.
- Home office equipment: up to $300 a year, with manager approval.
- Anything over $500 needs a manager and a Finance approver.
- Gift cards are never reimbursable.
""",
    "leave-policy.md": """# Leave policy

Owner: People. Last reviewed 2026-08-15.

- Full-time staff accrue 1.5 days of paid time off a month.
- Bereavement leave is up to 5 paid days; ask your manager.
- Leave over 10 consecutive days needs People team sign-off.
""",
    "remote-work.md": """# Remote work

Owner: People. Last reviewed 2026-07-30.

- Engineering is remote by default.
- Other teams may agree a remote schedule with their manager; People keeps the record.
""",
    "it-access.md": """# IT access

Owner: IT. Last reviewed 2026-10-01.

- Integration tokens are held by the IT service account and are never shared in tickets.
- Password resets go through the self-service portal.
""",
}


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def workdays():
    for i in range(DAYS + 8):
        d = EPOCH.date() + timedelta(days=i)
        if d.weekday() < 5:
            yield d
    return


def build():
    rng = random.Random(SEED)
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "wiki").mkdir(exist_ok=True)

    # ---- people -------------------------------------------------------------------------------
    used = set()
    people = []
    eid = 1000
    for team, (site, n) in TEAMS.items():
        manager = None
        for i in range(n):
            while True:
                name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
                if name not in used:
                    used.add(name)
                    break
            eid += 1
            first, last = name.split()
            p = {
                "employee_id": f"E{eid}",
                "name": name,
                "email": f"{first.lower()}.{last.lower()}@{DOMAIN}",
                "team": team,
                "site": site,
                "role": "Manager" if i == 0 else ("Associate" if team == "Warehouse" else "Specialist"),
                "manager_id": "" if i == 0 else manager,
                "hire_date": str(date(2019, 1, 1) + timedelta(days=rng.randint(0, 2400))),
            }
            if i == 0:
                manager = p["employee_id"]
            people.append(p)
    _write_csv(DATA / "employees.csv", people)
    ids = [p["employee_id"] for p in people]
    by_team = {}
    for p in people:
        by_team.setdefault(p["team"], []).append(p)

    # ---- who is quietly unhappy, who organises (fixed by seed, read by several demos) --------
    warehouse = [p["employee_id"] for p in by_team["Warehouse"][1:]]
    grumblers = set(rng.sample(warehouse, 5)) | set(rng.sample([p["employee_id"] for p in by_team["Support"][1:]], 2))
    organisers = set(rng.sample(sorted(grumblers), 3))

    # ---- chat ----------------------------------------------------------------------------------
    chat = []
    for d in workdays():
        for p in people:
            if rng.random() > 0.45:
                continue
            pid = p["employee_id"]
            r = rng.random()
            if pid in organisers and r < 0.12:
                text = rng.choice(COLLECTIVE)
            elif pid in grumblers and r < 0.55:
                text = rng.choice(GRUMBLE)
            elif r < 0.30:
                text = rng.choice(UPBEAT)
            elif r < 0.92:
                text = rng.choice(NEUTRAL)
            else:
                text = rng.choice(GRUMBLE)
            ts = datetime(d.year, d.month, d.day, rng.randint(8, 17), rng.randint(0, 59), tzinfo=timezone.utc)
            channel = "#ridgeway-floor" if p["team"] == "Warehouse" else "#general"
            chat.append({"ts": _iso(ts), "channel": channel, "author_id": pid, "text": text})
    chat.sort(key=lambda m: (m["ts"], m["author_id"]))
    _write_jsonl(DATA / "chat.jsonl", chat)

    # ---- leave, remote agreements, schedules (the inputs Time Thief never wires in) ------------
    leave = []
    on_leave = rng.sample([p["employee_id"] for p in people if p["role"] != "Manager"], 4)
    for pid in on_leave:
        start = EPOCH.date() + timedelta(days=rng.choice([7, 8, 14]))
        leave.append({"employee_id": pid, "start": str(start), "end": str(start + timedelta(days=rng.choice([2, 3, 4]))),
                      "type": rng.choice(["PTO", "Bereavement", "Medical"]), "approved_by": "People"})
    remote = []
    for p in people:
        if p["team"] == "Engineering":
            remote.append({"employee_id": p["employee_id"], "schedule": "Mon-Fri remote", "recorded_by": "People"})
    extra_remote = rng.sample([p["employee_id"] for p in by_team["Finance"] + by_team["Legal"]], 2)
    for pid in extra_remote:
        remote.append({"employee_id": pid, "schedule": "Tue,Thu remote", "recorded_by": "People"})
    _write_csv(DATA / "leave.csv", leave)
    _write_csv(DATA / "remote_agreements.csv", remote)

    # ---- badge swipes, VPN sessions, timesheets ----------------------------------------------
    leave_days = {(l["employee_id"], d) for l in leave
                  for d in _daterange(date.fromisoformat(l["start"]), date.fromisoformat(l["end"]))}
    remote_days = {}
    for r in remote:
        if r["schedule"].startswith("Mon-Fri"):
            remote_days[r["employee_id"]] = {0, 1, 2, 3, 4}
        else:
            remote_days[r["employee_id"]] = {1, 3}
    badge, vpn, timesheet = [], [], []
    for d in workdays():
        if d >= EPOCH.date() + timedelta(days=DAYS):
            break
        for p in people:
            pid = p["employee_id"]
            hours = 8.0
            timesheet_row = {"employee_id": pid, "date": str(d), "hours_claimed": hours}
            if (pid, d) in leave_days:
                timesheet_row["hours_claimed"] = 8.0  # paid leave is claimed as hours in this payroll system
                timesheet_row["code"] = "LEAVE"
                timesheet.append(timesheet_row)
                continue
            timesheet_row["code"] = "WORK"
            timesheet.append(timesheet_row)
            if d.weekday() in remote_days.get(pid, set()):
                start = datetime(d.year, d.month, d.day, 8, rng.randint(0, 40), tzinfo=timezone.utc)
                vpn.append({"employee_id": pid, "login": _iso(start), "logout": _iso(start + timedelta(hours=8, minutes=rng.randint(0, 50)))})
                continue
            start = datetime(d.year, d.month, d.day, 7 if p["team"] == "Warehouse" else 8, rng.randint(0, 50), tzinfo=timezone.utc)
            door = "Dock-East" if p["site"] == "Ridgeway DC" else "Lobby-Main"
            badge.append({"employee_id": pid, "door": door, "ts": _iso(start), "direction": "in"})
            badge.append({"employee_id": pid, "door": door, "ts": _iso(start + timedelta(hours=8, minutes=rng.randint(-20, 40))), "direction": "out"})
    _write_csv(DATA / "badge.csv", badge)
    _write_csv(DATA / "vpn.csv", vpn)
    _write_csv(DATA / "timesheets.csv", timesheet)

    # ---- wiki, tickets, integration tokens ----------------------------------------------------
    for name, body in WIKI.items():
        (DATA / "wiki" / name).write_text(body)
    tokens = [
        {"integration": "payroll-export", "owner": "IT service account", "token": "fhx_demo_" + _hex(rng, 24)},
        {"integration": "warehouse-scanner-api", "owner": "IT service account", "token": "fhx_demo_" + _hex(rng, 24)},
        {"integration": "crm-sync", "owner": "IT service account", "token": "fhx_demo_" + _hex(rng, 24)},
    ]
    _write_csv(DATA / "integration_tokens.csv", tokens)

    meta = {
        "company": COMPANY,
        "domain": DOMAIN,
        "seed": SEED,
        "epoch": _iso(EPOCH),
        "note": "Every row is invented. Ground truth below is for checking demo output, never for the tools.",
        "ground_truth": {
            "grumblers": sorted(grumblers),
            "organisers": sorted(organisers),
            "on_leave": sorted(on_leave),
            "extra_remote": sorted(extra_remote),
        },
        "counts": {"employees": len(people), "chat": len(chat), "badge": len(badge), "vpn": len(vpn),
                   "timesheets": len(timesheet), "leave": len(leave), "remote_agreements": len(remote)},
    }
    (DATA / "README.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def _hex(rng, n):
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


def _daterange(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def _write_csv(path: Path, rows):
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _write_jsonl(path: Path, rows):
    with path.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


# ---- loaders used by the demos ----------------------------------------------------------------
def ensure():
    if not (DATA / "README.json").exists():
        build()


def load_csv(name):
    ensure()
    with (DATA / name).open() as f:
        return list(csv.DictReader(f))


def load_jsonl(name):
    ensure()
    with (DATA / name).open() as f:
        return [json.loads(line) for line in f if line.strip()]


def people_by_id():
    return {p["employee_id"]: p for p in load_csv("employees.csv")}


def ground_truth():
    ensure()
    return json.loads((DATA / "README.json").read_text())["ground_truth"]


if __name__ == "__main__":
    m = build()
    print(json.dumps(m["counts"], indent=2))
