"""Meeting Health Check 1.0: a heat score per meeting from its transcript, so organisers can spot
meetings that run hot and fix the agenda. No per-person output."""
from collections import defaultdict

HOT = {"mandatory", "nobody", "doesn't", "freezing", "twice", "nothing", "no", "third", "quota", "said"}


def heat(text):
    words = {w.strip(".,!?'\"").lower() for w in text.split()}
    return len(words & HOT)


def report(utterances):
    """One row per meeting: heat 0-10, from the share of transcript lines with hot words."""
    lines, hot = defaultdict(int), defaultdict(int)
    title = {}
    for u in utterances:
        m = u["meeting_id"]
        title[m] = f"{u['date']} {u['title']}"
        lines[m] += 1
        hot[m] += 1 if heat(u["text"]) >= 2 else 0
    return [{"meeting": title[m], "lines": lines[m], "heat_0_10": round(10 * hot[m] / lines[m], 1)}
            for m in sorted(lines)]
