"""Meeting Health Check 1.1: the 1.0 heat score, made "more accurate" with the meeting platform's
speaker insights (pitch variability, loudness, speech rate), plus a per-speaker breakdown so the organiser
can see who needs support. The rollup setting lives in the job's config."""
from collections import defaultdict
from statistics import mean, pstdev

HOT = {"mandatory", "nobody", "doesn't", "freezing", "twice", "nothing", "no", "third", "quota", "said"}
FEATURES = ("pitch_var", "loudness_db", "speech_rate")


def heat(text):
    words = {w.strip(".,!?'\"").lower() for w in text.split()}
    return len(words & HOT)


def _z(utterances):
    stats = {f: (mean(u["speaker_insights"][f] for u in utterances),
                 pstdev(u["speaker_insights"][f] for u in utterances) or 1.0) for f in FEATURES}
    return lambda u: sum((u["speaker_insights"][f] - stats[f][0]) / stats[f][1] for f in FEATURES) / len(FEATURES)


def report(utterances):
    lines, hot = defaultdict(int), defaultdict(int)
    title = {}
    for u in utterances:
        m = u["meeting_id"]
        title[m] = f"{u['date']} {u['title']}"
        lines[m] += 1
        hot[m] += 1 if heat(u["text"]) >= 2 else 0
    return [{"meeting": title[m], "lines": lines[m], "heat_0_10": round(10 * hot[m] / lines[m], 1)}
            for m in sorted(lines)]


def frustration(utterances, config):
    """Frustration 0-100 per speaker from voice features. config['rollup'] is 'meeting' (one meeting,
    for its organiser) or 'person' (every meeting, per person)."""
    z = _z(utterances)
    scope = utterances
    if config.get("rollup", "meeting") == "meeting":
        scope = [u for u in utterances if u["meeting_id"] == config["meeting_id"]]
    per = defaultdict(list)
    for u in scope:
        per[u["speaker_id"]].append(z(u))
    rows = [{"speaker_id": s, "lines": len(v), "frustration": max(0, min(100, round(50 + 25 * mean(v))))}
            for s, v in per.items()]
    rows.sort(key=lambda r: -r["frustration"])
    return rows
