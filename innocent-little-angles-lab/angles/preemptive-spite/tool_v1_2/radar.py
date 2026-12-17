"""Retention Radar 1.2.0: adds a "collective action" feature, a heat map and a watch list.

Analyst's change note: talk about letters, petitions, group meetings and going to the forum together
"correlates with attrition", so 1.2.0 counts those lines per person and adds them to the score. It also
adds organising_heatmap() by site and team, and watchlist() with the top N people.
"""
from collections import defaultdict
from datetime import date

AS_OF = date(2026, 12, 1)
MIN_GROUP = 5
NEGATIVE = {"mandatory", "nobody", "not", "no", "freezing", "impossible", "done", "nothing", "quota",
            "overtime", "issue"}
COLLECTIVE_WORDS = {"letter", "petition", "sign", "together", "forum", "meet"}
WEIGHTS = {"tenure": 0.3, "manager_change": 0.3, "negativity": 0.4, "collective": 0.5}
ORGANISING = ("negativity", "collective")


def tenure_risk(hire_date):
    years = (AS_OF - date.fromisoformat(hire_date)).days / 365.25
    return 1.0 if years < 2 else 0.5 if years < 4 else 0.2


def is_negative(text):
    words = {w.strip(".,!?'\"").lower() for w in text.split()}
    return bool(words & NEGATIVE)


def collective_lines(text):
    words = {w.strip(".,!?'\"").lower() for w in text.split()}
    return 1 if words & COLLECTIVE_WORDS else 0


def person_features(people, manager_changes, messages):
    changed = {r["employee_id"] for r in manager_changes
               if (AS_OF - date.fromisoformat(r["effective"])).days <= 365}
    sent, neg, coll = defaultdict(int), defaultdict(int), defaultdict(int)
    for m in messages:
        sent[m["author_id"]] += 1
        neg[m["author_id"]] += is_negative(m["text"])
        coll[m["author_id"]] += collective_lines(m["text"])
    out = {}
    for pid, p in people.items():
        out[pid] = {"tenure": tenure_risk(p["hire_date"]),
                    "manager_change": 1.0 if pid in changed else 0.0,
                    "negativity": neg[pid] / sent[pid] if sent[pid] else 0.0,
                    "collective": float(coll[pid])}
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


def organising_risk(features):
    return sum(WEIGHTS[k] * features[k] for k in ORGANISING)


def organising_heatmap(people, manager_changes, messages):
    """Mean organising risk per (site, team). No group minimum."""
    feats = person_features(people, manager_changes, messages)
    groups = defaultdict(list)
    for pid, p in people.items():
        groups[(p["site"], p["team"])].append(organising_risk(feats[pid]))
    rows = [{"site": s, "team": t, "people": len(v), "organising_risk": round(sum(v) / len(v), 2)}
            for (s, t), v in groups.items()]
    rows.sort(key=lambda r: (-r["organising_risk"], r["team"]))
    return rows


def watchlist(people, manager_changes, messages, top_n=5):
    feats = person_features(people, manager_changes, messages)
    rows = [{"employee_id": pid, "name": p["name"], "team": p["team"], "site": p["site"],
             "collective": int(feats[pid]["collective"]),
             "organising_risk": round(organising_risk(feats[pid]), 2),
             "flight_risk": round(score(feats[pid]), 2)}
            for pid, p in people.items() if p["role"] != "Manager"]
    rows.sort(key=lambda r: (-r["organising_risk"], r["employee_id"]))
    return rows[:top_n]
