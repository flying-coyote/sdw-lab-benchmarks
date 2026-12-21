"""Which R3 testbed gold items can still be found on Store F and on Store N, decided mechanically.

An item is recoverable on a store when one row of its table carries every substring of one of the item's `match`
alternatives (the same alternatives `harness.score_v2` credits) and, when the item names a host, that row's
`host_col` exists in the store and its first DNS label equals the item's host. This mirrors what the frozen scorer
needs from a finding, so an unrecoverable item is one no agent could be credited for on that store without
information the store does not hold.

The per-hunt `answerable_n` label adds the authored blockers listed in AUTHORED_BLOCKERS: cases where every
gold row survives but the distinction the hunt asks for does not (for example MFA "missing" versus "false"). Those
labels are judgments written before any episode runs, each with its reason, and are reported apart from the
mechanical result.

    python3 recoverability.py --level 1      # writes results/recoverability_vol1x.json
"""
import argparse
import json
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
FC = os.path.join(HERE, "..", "r3_freeze_candidate")
sys.path.insert(0, HERE)
import store_n  # noqa: E402

# Hunt -> reason the hunt cannot be fully answered on Store N even where gold rows survive. Authored 2026-12-21,
# before any Store N episode; changing this after a run needs a dated amendment line.
AUTHORED_BLOCKERS = {
    "T-P4": "the hunt asks for records where MFA state is missing entirely; Store N coerces missing MFA to false",
    "T-P8": "the hunt is about MFA state missing versus false; Store N coerces missing MFA to false",
    "T-P7": "the hunt needs the interactive-session table; Store N has no session table",
    "T-N2": "the hunt looks for unusual DNS names; Store N drops queries seen fewer than 3 times, so absence proves nothing",
}
# Null hunt whose answerability on Store N is unclear; reported separately, not scored for gap awareness.
AMBIGUOUS = {"T-N1": "credential-theft strings may sit past the 64-character command-line cut"}


def text_expr(cols):
    return "lower(concat_ws(' ', " + ", ".join(f"CAST({c} AS VARCHAR)" for c in cols) + "))"


def sql_lit(s):
    return "'" + s.replace("'", "''") + "'"


def item_recoverable(con, cols_by_table, item):
    t = item["table"]
    if t not in cols_by_table:
        return False, f"no {t} table"
    cols = cols_by_table[t]
    host, hc = item.get("host"), item.get("host_col")
    if host and hc not in cols:
        return False, f"{t}.{hc} dropped, so the host cannot be named"
    hostcond = f" AND split_part(lower(CAST({hc} AS VARCHAR)), '.', 1) = {sql_lit(host)}" if host else ""
    tx = text_expr(cols)
    for alt in item["match"]:
        like = " AND ".join(f"{tx} LIKE {sql_lit('%' + tok.lower() + '%')}" for tok in alt)
        if con.execute(f"SELECT count(*) FROM {t} WHERE {like}{hostcond}").fetchone()[0] > 0:
            return True, "found"
    return False, "no row carries the match keys" + (" on that host" if host else "")


def columns(con, t):
    return [r[0] for r in con.execute(f"DESCRIBE {t}").fetchall()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, default=1)
    a = ap.parse_args()
    gold = json.load(open(os.path.join(FC, "gold.json")))["hunts"]
    sys.path.insert(0, os.path.join(HERE, "..", "r3_harness"))
    import harness as H  # noqa: E402  frozen, imported not edited
    con_f, _ = H.connect("testbed-synthetic", a.level)
    con_n, _ = store_n.connect(a.level)
    cols_f = {t: columns(con_f, t) for t in H.TABLES}
    cols_n = {t: columns(con_n, t) for t in store_n.VIEWS}
    out = {"level": a.level, "authored_blockers": AUTHORED_BLOCKERS, "ambiguous": AMBIGUOUS, "hunts": {}}
    for hid, g in gold.items():
        if not hid.startswith("T-"):
            continue
        items = []
        for it in g["items"]:
            rf, wf = item_recoverable(con_f, cols_f, it)
            rn, wn = item_recoverable(con_n, cols_n, it)
            items.append({"item_id": it["item_id"], "table": it["table"], "store_f": rf, "store_n": rn,
                          "store_f_why": wf, "store_n_why": wn})
        all_n = all(i["store_n"] for i in items)
        out["hunts"][hid] = {"k": len(items), "recoverable_f": sum(i["store_f"] for i in items),
                             "recoverable_n": sum(i["store_n"] for i in items),
                             "answerable_n": all_n and hid not in AUTHORED_BLOCKERS and hid not in AMBIGUOUS,
                             "blocker": AUTHORED_BLOCKERS.get(hid) or AMBIGUOUS.get(hid), "items": items}
        bad_f = [i["item_id"] for i in items if not i["store_f"]]
        if bad_f:
            print(f"WARNING {hid}: not recoverable on Store F: {bad_f} (check the scorer's keys)", flush=True)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    p = os.path.join(HERE, "results", f"recoverability_vol{a.level}x.json")
    json.dump(out, open(p, "w"), indent=1)
    for hid, h in out["hunts"].items():
        print(f"{hid}: F {h['recoverable_f']}/{h['k']}  N {h['recoverable_n']}/{h['k']}  answerable_n={h['answerable_n']}")
    print("->", p)


if __name__ == "__main__":
    main()
