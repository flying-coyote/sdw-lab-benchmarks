"""Builds the R3 run manifests from hunts.json. Deterministic apart from the pin block (live agy). No agy LLM calls.
  run_manifest.json              the cell set R3.md lines 139-141 count: 48 evidence + 24 no-data cells, 576 episodes
  run_manifest_as_reviewed.json  the cell set hunts.json encodes: testbed nulls at 1x only, 40 + 24 cells, 512 episodes
Usage: python3 make_manifest.py"""
import hashlib, json, os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
SEED, TRIALS, MODEL = 20261208, 8, "gemini-4-hydrogen-high"
hunts = json.load(open(os.path.join(HERE, "hunts.json")))["hunts"]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build(r3_literal):
    cells = []
    for h in hunts:
        if h["stratum"] == "apt29-real":
            levels = [1]
        elif h["kind"] == "positive" or r3_literal:
            levels = [1, 4, 16]
        else:
            levels = [1]
        for lv in levels:
            cells.append({"hunt": h["id"], "level": lv, "condition": "evidence", "stratum": h["stratum"], "kind": h["kind"]})
    for h in hunts:  # no-data: store withheld, so level is moot; recorded as 1
        cells.append({"hunt": h["id"], "level": 1, "condition": "nodata", "stratum": h["stratum"], "kind": h["kind"]})
    ev = sum(c["condition"] == "evidence" for c in cells)
    nd = len(cells) - ev
    return cells, ev, nd


ident = {}
try:
    ident["agy_version"] = subprocess.run(["agy", "--version"], capture_output=True, text=True).stdout.strip()
    out = subprocess.run(["agy", "models"], capture_output=True, text=True).stdout
    ident["agy_models_line"] = next(l.rstrip() for l in out.splitlines() if l.split("\t")[0] == MODEL)
    ident["agy_binary"] = os.path.realpath(subprocess.run(["which", "agy"], capture_output=True, text=True).stdout.strip())
    ident["agy_sha256"] = sha(ident["agy_binary"])
except Exception as e:  # noqa: BLE001
    ident["error"] = str(e)

for name, lit in (("run_manifest.json", True), ("run_manifest_as_reviewed.json", False)):
    cells, ev, nd = build(lit)
    n_ep = len(cells) * TRIALS
    m = {"name": name, "basis": "R3.md lines 139-141 (48 evidence cells + 24 no-data cells)" if lit else
         "hunts.json volume_levels as reviewed (testbed nulls at 1x only)",
         "model": MODEL, "backend": "agy", "trials": TRIALS, "seed": SEED, "step_cap": 12,
         "order_rule": "trial-outer; inside trial t, cells sorted by (hunt, level, condition) then shuffled by random.Random(f'{seed}:{t}')",
         "pin": ident,
         "counts": {"cells": len(cells), "evidence_cells": ev, "nodata_cells": nd, "episodes": n_ep,
                    "evidence_episodes": ev * TRIALS, "nodata_episodes": nd * TRIALS,
                    "calls_at_step_cap": ev * TRIALS * 12 + nd * TRIALS,
                    "calls_expected_6_75_steps": round(ev * TRIALS * 6.75 + nd * TRIALS)},
         "cells": cells}
    json.dump(m, open(os.path.join(HERE, name), "w"), indent=1)
    print(name, m["counts"])
