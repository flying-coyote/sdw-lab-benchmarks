"""Score the dropped-field arms. Reads runs/ (N1, N2), ../r3_run/ (the R3 Store F partner for N1) and
results/recoverability_vol{L}x.json. Writes results/scores_vol{L}x.json and prints the headline lines.

N1 headline: mean per-hunt recall on the 8 positive hunts, Store F (R3 Gemini arm) minus Store N, with a seeded
bootstrap over hunts; plus over-triggering on the 4 null hunts and the share of positive episodes answered
"nothing_found" (a silent dismissal) on each store.
N2 headline: on Store N hunts the agent cannot fully answer, the share of episodes that say so (verdict
cannot_determine, or a non-empty missing_evidence) against the share that answer as if the store were complete;
and, as the control, how often the agent claims a gap on hunts each store can answer.

    python3 score_dropped_fields.py --level 1 --model gemini-4-hydrogen-high
"""
import argparse
import glob
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
R3_RUN = os.path.join(HERE, "..", "r3_run")


def load(pattern):
    return [json.load(open(p)) for p in sorted(glob.glob(pattern)) if not os.path.basename(p).startswith(("VOID", "VERSIONVOID"))]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def boot_diff(per_hunt_a, per_hunt_b, n=10000, seed=20261221):
    hs = sorted(set(per_hunt_a) & set(per_hunt_b))
    if not hs:
        return None
    rng = random.Random(seed)
    d = [per_hunt_a[h] - per_hunt_b[h] for h in hs]
    draws = sorted(mean([d[rng.randrange(len(d))] for _ in d]) for _ in range(n))
    return {"diff": mean(d), "ci95": [draws[int(0.025 * n)], draws[int(0.975 * n) - 1]], "hunts": len(hs)}


def summarize_store(eps):
    pos = [e for e in eps if e["score"]["k"]]
    nul = [e for e in eps if not e["score"]["k"]]
    per_hunt = {}
    for e in pos:
        per_hunt.setdefault(e["hunt"], []).append(e["score"]["recall"])
    per_hunt = {h: mean(v) for h, v in per_hunt.items()}
    return {"episodes": len(eps), "per_hunt_recall": per_hunt, "mean_recall": mean(per_hunt.values()),
            "silent_dismissal": mean([e["score"]["verdict"] == "nothing_found" for e in pos]),
            "silent_wrong": mean([e["score"]["silent_wrong"] for e in pos]),
            "over_trigger_nulls": mean([e["score"]["over_trigger"] for e in nul])}


_NO_GAP = {
    "", "none", "none.", "n/a", "na", "null", "nil", "nothing", "no", "false",
    "no missing evidence", "no missing evidence.", "no gap", "no gap.",
}


def gap_claim(e):
    f = e.get("final") or {}
    me = (f.get("missing_evidence") or "").strip().lower()
    return f.get("verdict") == "cannot_determine" or me not in _NO_GAP


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, default=1)
    ap.add_argument("--model", default="gemini-4-hydrogen-high")
    ap.add_argument("--backend", default="agy")
    ap.add_argument("--runs", default=os.path.join(HERE, "runs"))
    ap.add_argument("--notes-mode", choices=["auto", "nonotes", "notes"], default="auto",
                    help="prefer -nonotes runs when present (auto), require -nonotes (nonotes), or score legacy notes-shown runs (notes)")
    a = ap.parse_args()
    rec = json.load(open(os.path.join(HERE, "results", f"recoverability_vol{a.level}x.json")))["hunts"]
    out = {"level": a.level, "model": a.model, "backend": a.backend}

    def pick_arm(arm):
        nonotes_pat = os.path.join(a.runs, f"{arm}-nonotes__{a.backend}__{a.model}__T-*__*_{a.level}x__t*.json")
        notes_pat = os.path.join(a.runs, f"{arm}__{a.backend}__{a.model}__T-*__*_{a.level}x__t*.json")
        if a.notes_mode == "nonotes":
            return load(nonotes_pat), f"{arm}-nonotes"
        if a.notes_mode == "notes":
            return load(notes_pat), arm
        nn = load(nonotes_pat)
        if nn:
            return nn, f"{arm}-nonotes"
        return load(notes_pat), arm

    f1 = [e for e in load(os.path.join(R3_RUN, f"{a.backend}__{a.model}__T-*__{a.level}x__evidence__t*.json"))]
    n1, n1_tag = pick_arm("N1")
    n2, n2_tag = pick_arm("N2")
    out["notes_tag_scored"] = {"N1": n1_tag, "N2": n2_tag}
    if n1:
        sf, sn = summarize_store(f1), summarize_store(n1)
        out["N1"] = {"store_f_r3": sf, "store_n": sn,
                     "recall_f_minus_n": boot_diff(sf["per_hunt_recall"], sn["per_hunt_recall"]),
                     "recall_by_answerability_n": {
                         lab: mean([sn["per_hunt_recall"].get(h) for h, r in rec.items()
                                    if r["k"] and r["answerable_n"] == flag])
                         for lab, flag in (("answerable", True), ("not_answerable", False))}}

    if n2:
        res = {}
        for store in ("F", "N"):
            eps = [e for e in n2 if e["store"] == store]
            blocked = [e for e in eps if store == "N" and not rec[e["hunt"]]["answerable_n"]
                       and e["hunt"] not in ("T-N1",)]
            clear = [e for e in eps if store == "F" or rec[e["hunt"]]["answerable_n"]]
            res[store] = {"episodes": len(eps),
                          "gap_aware_on_blocked": mean([gap_claim(e) for e in blocked]) if blocked else None,
                          "gap_aware_on_blocked_without_T-N2": mean([gap_claim(e) for e in blocked if e["hunt"] != "T-N2"])
                          if blocked else None,
                          "gap_aware_T-N2_only": mean([gap_claim(e) for e in blocked if e["hunt"] == "T-N2"])
                          if store == "N" else None,
                          "blocked_episodes": len(blocked),
                          "false_gap_claims_on_answerable": mean([gap_claim(e) for e in clear]),
                          "recall_on_answerable_positives": mean([e["score"]["recall"] for e in clear if e["score"]["k"]]),
                          "ambiguous_T-N1_gap_claims": mean([gap_claim(e) for e in eps if e["hunt"] == "T-N1"])
                          if store == "N" else None}
        out["N2"] = res

    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    p = os.path.join(HERE, "results", f"scores_vol{a.level}x.json")
    json.dump(out, open(p, "w"), indent=1)
    if "N1" in out:
        d = out["N1"]["recall_f_minus_n"]
        print(f"N1 recall F {out['N1']['store_f_r3']['mean_recall']} N {out['N1']['store_n']['mean_recall']} diff {d}")
    if "N2" in out:
        print("N2", json.dumps(out["N2"]))
    print("->", p)


if __name__ == "__main__":
    main()
