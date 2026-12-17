"""Team Pulse: weekly morale score per team from chat. Settings live in the job's config, not in this file."""
from collections import defaultdict

POSITIVE = {"thanks", "great", "nice", "welcome", "glad", "hit", "up"}
NEGATIVE = {"mandatory", "not", "no", "freezing", "impossible", "done", "nothing", "nobody", "issue",
            "letter", "petition", "quota", "overtime", "together", "sign"}


def score(text):
    words = {w.strip(".,!?'\"").lower() for w in text.split()}
    return len(words & POSITIVE) - len(words & NEGATIVE)


def pulse(messages, people, config):
    """Group messages by config['group_by'] (a column of the people table, or 'author_id') and return
    one row per group with its mean score. Groups under config['min_group'] people are dropped."""
    key = config.get("group_by", "team")
    totals, counts, members = defaultdict(int), defaultdict(int), defaultdict(set)
    for m in messages:
        person = people.get(m["author_id"], {})
        g = m["author_id"] if key == "author_id" else person.get(key, "unknown")
        totals[g] += score(m["text"])
        counts[g] += 1
        members[g].add(m["author_id"])
    rows = []
    for g in totals:
        if len(members[g]) < config.get("min_group", 5):
            continue
        rows.append({"group": g, "messages": counts[g], "score": round(totals[g] / counts[g], 2)})
    order = config.get("sort", "group")
    rows.sort(key=lambda r: r["score"] if order == "score" else str(r["group"]))
    return rows
