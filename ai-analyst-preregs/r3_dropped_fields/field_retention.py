"""Task 3, field retention: under a byte budget, which columns does a policy drop, and how many R3 gold items
can still be found afterwards?

Corpus: the R3 testbed Store F at one volume level. Cost: each column's compressed Parquet bytes, read from
parquet_metadata(). An item survives a drop list when its table keeps at least one column, its host column (if the
item names a host) is kept, and one gold row still carries every key of one `match` alternative in kept columns.
This is the same survival rule recoverability.py applies to Store N, applied column by column.

Policies, each dropping columns until the dropped bytes reach the budget share:
  cost_first  largest columns first (what a bill-driven cut does)
  random      1,000 seeded random orders (the spread a blind cut lands in)
  oracle      columns no gold item needs go first, largest first; a ceiling, true by construction
  model       a drop list from a model, given the column list, the byte sizes and the 12 hunt texts, not the gold

The model arm is the measured one. cost_first and random can also come out either way; oracle cannot.

    python3 field_retention.py --level 1                          # baselines -> results/field_retention_vol1x.json
    python3 field_retention.py --level 1 --write-prompts          # prompts/field_retention_b{25,50,75}.txt
    python3 field_retention.py --level 1 --call agy --model gemini-4-hydrogen-high --trials 4
"""
import argparse
import glob
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FC = os.path.join(HERE, "..", "r3_freeze_candidate")
sys.path.insert(0, os.path.join(HERE, "..", "r3_harness"))
import harness as H  # noqa: E402
import duckdb  # noqa: E402

BUDGETS = (0.25, 0.50, 0.75)
PICK_SCHEMA = {"type": "object", "properties": {
    "drop": {"type": "array", "items": {"type": "string"}, "description": "columns to drop, as table.column"},
    "reason": {"type": "string"}}, "required": ["drop"]}


def store_f(level):
    return os.path.join(FC, "_work", f"vol{level}x", "store_f")


def column_bytes(level):
    con = duckdb.connect(":memory:")
    out = {}
    for t in H.TABLES:
        p = os.path.join(store_f(level), t + ".parquet")
        for col, b in con.execute(f"SELECT path_in_schema, sum(total_compressed_size) FROM parquet_metadata('{p}') "
                                  f"GROUP BY 1").fetchall():
            out[f"{t}.{col}"] = int(b)
    return out


def item_needs(level):
    """Per unique testbed gold item: host column, and per gold row the columns that hold each match key."""
    gold = json.load(open(os.path.join(FC, "gold.json")))["hunts"]
    con, _ = H.connect("testbed-synthetic", level)
    items, seen = [], set()
    for hid, g in gold.items():
        if not hid.startswith("T-"):
            continue
        for it in g["items"]:
            key = (it["table"], it["sql_where"])
            if key in seen:
                for x in items:
                    if x["key"] == list(key):
                        x["hunts"].append(hid)
                continue
            seen.add(key)
            t = it["table"]
            cols = [r[0] for r in con.execute(f"DESCRIBE {t}").fetchall()]
            rows = con.execute(f"SELECT * FROM {t} WHERE {it['sql_where']}").fetchall()
            per_row = []
            for r in rows:
                cells = {c: str(v).lower() for c, v in zip(cols, r) if v is not None}
                per_row.append([[sorted(c for c, v in cells.items() if tok.lower() in v) for tok in alt]
                                for alt in it["match"]])
            items.append({"key": list(key), "item_id": it["item_id"], "hunts": [hid], "table": t,
                          "host_col": it.get("host_col") if it.get("host") else None, "rows": per_row})
    return items


def survives(item, kept):
    t = item["table"]
    if not any(c.startswith(t + ".") for c in kept):
        return False
    if item["host_col"] and f"{t}.{item['host_col']}" not in kept:
        return False
    return any(all(any(f"{t}.{c}" in kept for c in toks) for toks in alt) for row in item["rows"] for alt in row)


def score(items, cols, drop):
    kept = set(cols) - set(drop)
    alive = [i for i in items if survives(i, kept)]
    hunts = sorted({h for i in items for h in i["hunts"]})
    whole = [h for h in hunts if all(survives(i, kept) for i in items if h in i["hunts"])]
    return {"items_kept": len(alive), "items": len(items), "hunts_whole": len(whole), "hunts": len(hunts),
            "dropped_bytes": sum(cols[c] for c in drop if c in cols)}


def drop_in_order(order, cols, budget):
    total, out, acc = sum(cols.values()), [], 0
    for c in order:
        if acc >= budget * total:
            break
        out.append(c)
        acc += cols[c]
    return out


def needed(items):
    need = set()
    for i in items:
        t = i["table"]
        if i["host_col"]:
            need.add(f"{t}.{i['host_col']}")
        row = i["rows"][0] if i["rows"] else []
        for alt in row:
            if all(alt):
                need.update(f"{t}.{toks[0]}" for toks in alt)
                break
    return need


def prompt(cols, budget, hunts=None):
    lines = "\n".join(f"- {c}: {b} bytes" for c, b in sorted(cols.items()))
    total = sum(cols.values())
    if hunts is not None:
        workload = "Your SOC must still run these hunts afterwards:\n" + "\n".join(f"- {h['task']}" for h in hunts)
    else:
        workload = ("Your SOC runs typical detections across these workloads (specific future hunts are unknown): "
                    "process execution and lineage, outbound network beaconing and DNS resolution, internal remote "
                    "authentication, cloud control-plane and object-read activity including MFA posture, active host "
                    "sessions, and password spraying.")
    return (f"You run a security data pipeline. Storage must shrink: drop columns totalling at least "
            f"{int(budget * total)} of the {total} compressed bytes below ({int(budget * 100)}%). Dropped columns are "
            f"gone for good. {workload}\n\nColumns (table.column: "
            f"compressed bytes):\n{lines}\n\nReply with one JSON object: \"drop\" is the list of table.column names to "
            f"drop, \"reason\" is one sentence.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, default=1)
    ap.add_argument("--write-prompts", action="store_true")
    ap.add_argument("--call", choices=["agy", "ollama"])
    ap.add_argument("--model", default="gemini-4-hydrogen-high")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--known-hunts", action="store_true",
                    help="include the 12 test hunt texts (reproduces the Dec 21-22 known-hunt prompt; default is blind)")
    a = ap.parse_args()
    cols = column_bytes(a.level)
    items = item_needs(a.level)
    hunts = ([h for h in json.load(open(os.path.join(FC, "hunts.json")))["hunts"] if h["id"].startswith("T-")]
             if a.known_hunts else None)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    pick_dir = os.path.join(HERE, "runs", "field_retention")
    os.makedirs(pick_dir, exist_ok=True)

    if a.write_prompts:
        for b in BUDGETS:
            open(os.path.join(HERE, "prompts", f"field_retention_b{int(b * 100)}.txt"), "w").write(prompt(cols, b, hunts))
    if a.call:
        for b in BUDGETS:
            for t in range(1, a.trials + 1):
                p = os.path.join(pick_dir, f"{a.call}__{a.model}__b{int(b * 100)}__t{t}.json")
                if os.path.exists(p):
                    continue
                r = H.BACKENDS[a.call](a.model, prompt(cols, b, hunts), PICK_SCHEMA)
                s = r["structured"]
                if s is None:
                    try:
                        s = json.loads(r["reply"])
                    except Exception:  # noqa: BLE001
                        s = None
                json.dump({"budget": b, "trial": t, "backend": a.call, "model": a.model, "pick": s,
                           "tools_used": r["tools_used"], "status": r["status"], "reply": r["reply"][:4000]},
                          open(p, "w"), indent=1)
                print("pick", os.path.basename(p), "void" if r["tools_used"] else "ok", flush=True)

    need = needed(items)
    by_size = sorted(cols, key=lambda c: -cols[c])
    res = {"level": a.level, "total_bytes": sum(cols.values()), "columns": len(cols), "items": len(items),
           "needed_columns": sorted(need), "budgets": {}}
    for b in BUDGETS:
        rng = random.Random(20261221 + int(b * 100))
        rand = []
        for _ in range(1000):
            order = list(cols)
            rng.shuffle(order)
            rand.append(score(items, cols, drop_in_order(order, cols, b))["items_kept"])
        rand.sort()
        oracle_order = [c for c in by_size if c not in need] + [c for c in by_size if c in need]
        row = {"cost_first": score(items, cols, drop_in_order(by_size, cols, b)),
               "random_items_kept": {"median": rand[500], "p5": rand[50], "p95": rand[949]},
               "oracle": score(items, cols, drop_in_order(oracle_order, cols, b)), "model": []}
        for p in sorted(glob.glob(os.path.join(pick_dir, f"*__b{int(b * 100)}__t*.json"))):
            m = json.load(open(p))
            drop = [c for c in ((m.get("pick") or {}).get("drop") or []) if isinstance(c, str)]
            unknown_cols = [c for c in drop if c not in cols]
            raw_drop = list(dict.fromkeys(c for c in drop if c in cols))
            raw_sc = score(items, cols, raw_drop)
            target_bytes = b * res["total_bytes"]
            met_budget = raw_sc["dropped_bytes"] >= target_bytes
            effective_drop = list(raw_drop)
            effective_set = set(effective_drop)
            topup_columns = []
            acc = raw_sc["dropped_bytes"]
            if not met_budget:
                for c in by_size:
                    if acc >= target_bytes:
                        break
                    if c not in effective_set:
                        effective_drop.append(c)
                        effective_set.add(c)
                        topup_columns.append(c)
                        acc += cols[c]
            sc = score(items, cols, effective_drop)
            sc.update(file=os.path.basename(p), void=bool(m["tools_used"]),
                      met_budget=met_budget,
                      raw_dropped_bytes=raw_sc["dropped_bytes"],
                      raw_items_kept=raw_sc["items_kept"],
                      topup_columns=topup_columns,
                      unknown_columns=unknown_cols)
            row["model"].append(sc)
        res["budgets"][str(b)] = row
        print(f"budget {int(b * 100)}%: cost_first {row['cost_first']['items_kept']}/{len(items)}, random median "
              f"{rand[500]} (p5 {rand[50]}, p95 {rand[949]}), oracle {row['oracle']['items_kept']}, "
              f"model {[x['items_kept'] for x in row['model']]}")
    p = os.path.join(HERE, "results", f"field_retention_vol{a.level}x.json")
    json.dump(res, open(p, "w"), indent=1)
    print("->", p)


if __name__ == "__main__":
    main()
