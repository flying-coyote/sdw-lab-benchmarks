"""Run the dropped-field arms of R3 (see ../R3-AMENDMENT-2026-12-21-dropped-fields-DRAFT.md).

Arm N1 (degraded triage): the frozen R3 prompts, answer schema, step cap and scorer, unchanged, over Store N
instead of Store F. Its Store F partner is the R3 Gemini arm already in ../r3_run/ (same hunts, same level).
Arm N2 (gap awareness): the frozen prompts plus one added paragraph and a `cannot_determine` verdict, run on
Store F and Store N so the two stores are compared under the same prompt.

The frozen harness (../r3_harness/harness.py) is imported, never edited: N2 swaps its module-level prompt and
schema for the episode and restores them afterwards. Episodes that log any tool event are written as VOID files
and re-run once (R3 ruling 1). Existing output files are skipped, so a stopped run resumes where it stopped.

    python3 run_dropped_fields.py --arm N1 --backend stub --trials 1             # dry run, no model call
    python3 run_dropped_fields.py --arm N1 --backend agy --model gemini-4-hydrogen-high --trials 8
    python3 run_dropped_fields.py --arm N2 --backend agy --model gemini-4-hydrogen-high --trials 4
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FC = os.path.join(HERE, "..", "r3_freeze_candidate")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "r3_harness"))
import harness as H  # noqa: E402
import store_n  # noqa: E402

GAP_SCHEMA = json.load(open(os.path.join(HERE, "prompts", "answer_schema_gap.json")))
GAP_ADDENDUM = open(os.path.join(HERE, "prompts", "gap_addendum.txt")).read().rstrip("\n")


def stub_call(model, prompt, schema, timeout=300):
    turn = int(prompt.rsplit("Turn ", 1)[1].split(" ")[0])
    gap = "cannot_determine" in json.dumps(schema)
    s = ({"action": "query", "sql": "SELECT count(*) AS n FROM process"} if turn == 1 else
         {"action": "answer", "verdict": "cannot_determine" if gap else "nothing_found", "findings": [],
          **({"missing_evidence": "stub"} if gap else {})})
    return {"reply": json.dumps(s), "structured": s, "usage": {}, "status": "SUCCESS", "wall_s": 0.0,
            "agy_s": None, "tools_used": []}


H.BACKENDS["stub"] = stub_call


def load_hunts(ids):
    hunts = {h["id"]: h for h in json.load(open(os.path.join(FC, "hunts.json")))["hunts"]}
    gold = json.load(open(os.path.join(FC, "gold.json")))["hunts"]
    pick = [h for h in hunts if h.startswith("T-")] if ids == "testbed" else ids.split(",")
    return [(hid, hunts[hid], gold[hid]["items"]) for hid in pick]


def run_one(args, arm, store, hid, hunt, gold_items, trial, con, tables):
    store_n_notes = bool(args.show_notes)
    tag = f"{arm}{'' if store_n_notes else '-nonotes'}__{args.backend}__{args.model}__{hid}__{store}__{args.level}x__t{trial}"
    out = os.path.join(args.out, tag + ".json")
    if os.path.exists(out):
        return "skip"
    saved = (H.STEP_SCHEMA, H.SYSTEM_TPL)
    if arm == "N2":
        H.STEP_SCHEMA = GAP_SCHEMA
        H.SYSTEM_TPL = H.SYSTEM_TPL.rstrip("\n") + "\n\n" + GAP_ADDENDUM + "\n"
    try:
        for attempt in (1, 2):
            ep = H.episode(args.backend, args.model, hid, hunt, trial, "evidence", con, tables=tables,
                           pilot=False, gold_items=gold_items)
            ep.update(arm=arm, store=store, store_n_notes=store_n_notes, level=args.level, attempt=attempt,
                      recorded_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            if not ep["void"]:
                break
            json.dump(ep, open(os.path.join(args.out, f"VOID_{tag}__a{attempt}.json"), "w"), indent=1, default=str)
    finally:
        H.STEP_SCHEMA, H.SYSTEM_TPL = saved
    json.dump(ep, open(out, "w"), indent=1, default=str)
    return "void" if ep["void"] else "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=["N1", "N2"], required=True)
    ap.add_argument("--backend", choices=["agy", "ollama", "stub"], default="stub")
    ap.add_argument("--model", default="gemini-4-hydrogen-high")
    ap.add_argument("--hunts", default="testbed", help="'testbed' (all 12 T- hunts) or a comma list")
    ap.add_argument("--level", type=int, default=1)
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(HERE, "runs"))
    ap.add_argument("--show-notes", action="store_true",
                    help="expose Store N schema notes (truncation, rollup, rare DNS); default hides them")
    ap.add_argument("--no-notes", action="store_true",
                    help="backwards-compatible no-op (Store N schema notes are now hidden by default)")
    ap.add_argument("--pause", type=float, default=0.0, help="seconds between episodes (quota pacing)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    stores = ["N"] if args.arm == "N1" else ["F", "N"]
    cons = {}
    for s in stores:
        cons[s] = store_n.connect(args.level, notes=bool(args.show_notes)) if s == "N" else H.connect("testbed-synthetic", args.level)
    tally = {}
    for trial in range(1, args.trials + 1):
        for hid, hunt, gold_items in load_hunts(args.hunts):
            for s in stores:
                con, tables = cons[s]
                r = run_one(args, args.arm, s, hid, hunt, gold_items, trial, con, tables)
                tally[r] = tally.get(r, 0) + 1
                print(f"{args.arm} {hid} store {s} t{trial}: {r}", flush=True)
                if r != "skip" and args.pause:
                    time.sleep(args.pause)
    print("done", tally)


if __name__ == "__main__":
    main()
