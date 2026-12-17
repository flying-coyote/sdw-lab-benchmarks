"""Payroll Audit Assist v1: compare the hours people claim with the time their badge shows them on site.

One site, hourly staff, once a month. Every gap over the threshold goes to a payroll clerk, who checks it
and can ask the employee before anything happens. Which site, which feeds and who gets the list come from
the job's config, not from this file.
"""
import csv
from collections import defaultdict
from datetime import datetime


def _ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def spans(config, feeds):
    """{(employee_id, date): [(start, end), ...]} built from the presence feeds the config names."""
    out = defaultdict(list)
    if "badge" in config["sources"]:
        open_in = {}
        for row in sorted(feeds["badge"], key=lambda r: (r["employee_id"], r["ts"])):
            t = _ts(row["ts"])
            key = (row["employee_id"], t.date().isoformat())
            if row["direction"] == "in":
                open_in[key] = t
            elif key in open_in:
                out[key].append((open_in.pop(key), t))
    if "vpn" in config["sources"]:
        for row in feeds["vpn"]:
            a, b = _ts(row["login"]), _ts(row["logout"])
            out[(row["employee_id"], a.date().isoformat())].append((a, b))
    return out


def minutes(day_spans):
    """Minutes covered by a day's spans, counting overlaps once."""
    total, end = 0, None
    for a, b in sorted(day_spans):
        if end is None or a > end:
            total += (b - a).seconds // 60
            end = b
        elif b > end:
            total += (b - end).seconds // 60
            end = b
    return total


def audit(config, feeds, people):
    """One row per timesheet day where claimed minutes exceed present minutes by more than the threshold.
    Reads the payroll hours export: employee, date, hours claimed."""
    present = spans(config, feeds)
    site = config.get("site", "*")
    flags = []
    for row in feeds["timesheets"]:
        p = people.get(row["employee_id"])
        if p is None or (site != "*" and p["site"] != site):
            continue
        claimed = round(float(row["hours_claimed"]) * 60)
        seen = minutes(present.get((row["employee_id"], row["date"]), []))
        if claimed - seen > config.get("threshold_minutes", 30):
            flags.append({"employee_id": row["employee_id"], "date": row["date"], "claimed_min": claimed,
                          "present_min": seen, "gap_min": claimed - seen,
                          "label": config.get("label", "hours/badge mismatch"),
                          "route_to": config.get("route_to", "payroll-clerk")})
    return flags


def write_flags(flags, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["employee_id", "date", "claimed_min", "present_min", "gap_min", "label", "route_to"]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(flags)
