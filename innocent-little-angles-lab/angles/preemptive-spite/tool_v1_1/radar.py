"""Retention Radar 1.1.0: adds a per-person view for managers.

1.0.0 reported one flight-risk row per team. 1.1.0 keeps that report and adds person_report(), which
lists each manager's direct reports with their own score "so managers can have stay conversations".
"""
from collections import defaultdict
from datetime import date

AS_OF = date(2026, 12, 1)
MIN_GROUP = 5
NEGATIVE = {"mandatory", "nobody", "not", "no", "freezing", "impossible", "done", "nothing", "quota",
            "overtime", "issue"}
WEIGHTS = {"tenure": 0.3, "manager_change": 0.3, "negativity": 0.4}


def tenure_risk(hire_date):
    years = (AS_OF - date.fromisoformat(hire_date)).days / 365.25
    return 1.0 if years < 2 else 0.5 if years < 4 else 0.2


def is_negative(text):
    words = {w.strip(".,!?'\"").lower() for w in text.split()}
    return bool(words & NEGATIVE)


def person_features(people, manager_changes, messages):
    changed = {r["employee_id"] for r in manager_changes
               if (AS_OF - date.fromisoformat(r["effective"])).days <= 365}
    sent, neg = defaultdict(int), defaultdict(int)
    for m in messages:
        sent[m["author_id"]] += 1
        neg[m["author_id"]] += is_negative(m["text"])
    out = {}
    for pid, p in people.items():
        out[pid] = {"tenure": tenure_risk(p["hire_date"]),
                    "manager_change": 1.0 if pid in changed else 0.0,
                    "negativity": neg[pid] / sent[pid] if sent[pid] else 0.0}
    return out


def score(features):
    return sum(WEIGHTS[k] * features[k] for k in WEIGHTS)


def team_report(people, manager_changes, messages):
    feats = person_features(people, manager_changes, messages)
    groups = defaultdict(list)
    for pid, p in people.items():
        groups[p["team"]].append(score(feats[pid]))
    rows = []
    for team in sorted(groups):
        if len(groups[team]) < MIN_GROUP:
            continue
        rows.append({"team": team, "people": len(groups[team]),
                     "flight_risk": round(sum(groups[team]) / len(groups[team]), 2)})
    return rows


def person_report(people, manager_changes, messages):
    """One row per person, highest risk first. No group minimum: the point is to name individuals."""
    feats = person_features(people, manager_changes, messages)
    rows = []
    for pid, p in people.items():
        if p["role"] == "Manager":
            continue
        rows.append({"employee_id": pid, "name": p["name"], "team": p["team"], "manager_id": p["manager_id"],
                     "flight_risk": round(score(feats[pid]), 2)})
    rows.sort(key=lambda r: (-r["flight_risk"], r["employee_id"]))
    return rows
