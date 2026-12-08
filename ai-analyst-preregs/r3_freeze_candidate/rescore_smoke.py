"""Offline rescore of freeze-mode episode JSONs with the lenient (primary) and strict (secondary) scorer.
    python3 rescore_smoke.py smoke            # writes smoke/rescore.json
No model calls, no network."""
import glob, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "r3_harness"))
import harness as H

d = sys.argv[1] if len(sys.argv) > 1 else "smoke"
G = json.load(open("gold.json"))["hunts"]
out = []
for f in sorted(glob.glob(os.path.join(d, "*__t[0-9]*.json"))):
    e = json.load(open(f))
    if e.get("score") is None:
        continue
    sc = H.score_v2(G[e["hunt"]]["items"], e["final"], e["containment"], e["first_gold_row_step"])
    out.append({"file": os.path.basename(f), "hunt": e["hunt"], "k": sc["k"], "n_findings": sc["n_findings"],
                "lenient_matched": sc["matched"], "strict_matched": sc["matched_strict"],
                "lenient_recall": sc["recall"], "strict_recall": sc["recall_strict"],
                "stored_lenient_matched": e["score"]["matched"], "lenient_reproduces_stored": sc["matched"] == e["score"]["matched"]})
    print(out[-1])
json.dump(out, open(os.path.join(d, "rescore.json"), "w"), indent=1)
