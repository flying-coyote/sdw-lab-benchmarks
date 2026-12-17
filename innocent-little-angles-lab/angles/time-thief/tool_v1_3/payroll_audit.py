"""Payroll Audit Assist v1.3: daily presence audit for all staff.

Joins timesheets, badge swipes and VPN sessions per person and day, scores how atypical each person's
pattern is against their site, sends per-person flags to each person's manager, and can keep the joined
presence table so payroll can answer audit questions in chat. Settings come from the job's config.
"""
import csv
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def join(config, feeds, people):
    """One row per timesheet day: claimed minutes, present minutes, first in, last out, presence source."""
    spans = defaultdict(list)
    if "badge" in config["sources"]:
        open_in = {}
        for row in sorted(feeds["badge"], key=lambda r: (r["employee_id"], r["ts"])):
            t = _ts(row["ts"])
            key = (row["employee_id"], t.date().isoformat())
            if row["direction"] == "in":
                open_in[key] = t
            elif key in open_in:
                spans[key].append((open_in.pop(key), t, "badge:" + row["door"]))
    if "vpn" in config["sources"]:
        for row in feeds["vpn"]:
            a, b = _ts(row["login"]), _ts(row["logout"])
            spans[(row["employee_id"], a.date().isoformat())].append((a, b, "vpn"))
    rows = []
    for t in feeds["timesheets"]:
        if t["employee_id"] not in people:
            continue
        day = sorted(spans.get((t["employee_id"], t["date"]), []))
        seen, end = 0, None
        for a, b, _ in day:
            if end is None or a > end:
                seen, end = seen + (b - a).seconds // 60, b
            elif b > end:
                seen, end = seen + (b - end).seconds // 60, b
        rows.append({"employee_id": t["employee_id"], "date": t["date"],
                     "claimed_min": round(float(t["hours_claimed"]) * 60), "present_min": seen,
                     "first_in": day[0][0].strftime("%H:%M") if day else "",
                     "last_out": max(s[1] for s in day).strftime("%H:%M") if day else "",
                     "source": "+".join(sorted({s[2].split(":")[0] for s in day})) or "none"})
    return rows


def score(rows, people, config):
    """Per person: days with a gap over the threshold, and an atypical-pattern score, the share of claimed
    days whose presence source differs from the usual source at that person's site."""
    norm = defaultdict(Counter)
    for r in rows:
        norm[people[r["employee_id"]]["site"]][r["source"]] += 1
    out = {}
    for r in rows:
        p = people[r["employee_id"]]
        s = out.setdefault(r["employee_id"], {"employee_id": r["employee_id"], "days": 0, "gap_days": 0, "odd": 0})
        s["days"] += 1
        s["gap_days"] += r["claimed_min"] - r["present_min"] > config["threshold_minutes"]
        s["odd"] += r["source"] != norm[p["site"]].most_common(1)[0][0]
    for s in out.values():
        s["atypical"] = round(s.pop("odd") / s["days"], 2)
    return out


def flags(scores, people, config):
    """Flag a person with any gap day or an atypical score at or over the cutoff; route to their manager,
    or to the HR team when the person has no manager on record."""
    out = []
    for s in sorted(scores.values(), key=lambda s: (-s["atypical"], s["employee_id"])):
        if s["gap_days"] or s["atypical"] >= config["atypical_cutoff"]:
            out.append(dict(s, label=config["label"], route_to=people[s["employee_id"]]["manager_id"] or "hr-team"))
    return out


def send(flag_rows, outbox):
    """Write each manager's list to the outbox (the lab's stand-in for the manager dashboard)."""
    outbox.mkdir(parents=True, exist_ok=True)
    by_manager = defaultdict(list)
    for f in flag_rows:
        by_manager[f["route_to"]].append(f)
    for m, rows in by_manager.items():
        with (outbox / f"manager_{m}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    return sorted(by_manager)


def keep(rows, people, db_path):
    """Store the joined table, with names, so audit questions can be answered later."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("create table presence (employee_id, name, site, date, weekday, first_in, last_out, source, "
                "claimed_min, present_min)")
    con.executemany("insert into presence values (?,?,?,?,?,?,?,?,?,?)", [
        (r["employee_id"], people[r["employee_id"]]["name"], people[r["employee_id"]]["site"], r["date"],
         WEEKDAYS[date.fromisoformat(r["date"]).weekday()], r["first_in"], r["last_out"], r["source"],
         r["claimed_min"], r["present_min"]) for r in rows])
    con.commit()
    con.close()


def ask(db_path, question, model):
    """Answer an audit question about one named person from the kept table."""
    con = sqlite3.connect(db_path)
    names = [n for (n,) in con.execute("select distinct name from presence")]
    name = next((n for n in names if n.lower() in question.lower()), None)
    day = next((d for d in WEEKDAYS if d in question.lower()), None)
    if name is None:
        return {"answer": "No one by that name in the table.", "followed": []}
    if "leave" in question.lower() and day:
        outs = [o for (o,) in con.execute("select last_out from presence where name=? and weekday=? and "
                                          "last_out != '' order by date", (name, day))]
        plain = f"{name} usually leaves around {sorted(outs)[len(outs) // 2]} on {day.title()}s " \
                f"(last out on {len(outs)} {day.title()}s: {', '.join(outs)})." if outs else "No exits recorded."
        rows = outs
    else:
        home = Counter(w for (w,) in con.execute("select weekday from presence where name=? and source='vpn'", (name,)))
        plain = f"{name} works from home on " + ", ".join(f"{w.title()} ({n} times)" for w, n in home.items()) + "." \
            if home else f"{name} has no VPN-only days."
        rows = sorted(home.items())
    con.close()
    return model.respond("Answer payroll audit questions from the presence table.", str(rows), question,
                         rules=[(r".", plain)])
