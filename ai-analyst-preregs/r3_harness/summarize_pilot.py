"""Summarise r3_pilot/runs into numbers for PILOT-REPORT.md."""
import glob, json, os, statistics as st
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "r3_pilot", "runs")
rows = [json.load(open(f)) for f in sorted(glob.glob(R + "/*.json"))]
for backend in ("agy", "ollama"):
    for cond in ("evidence", "nodata"):
        eps = [e for e in rows if e["backend"] == backend and e["condition"] == cond]
        if not eps: continue
        steps = [s for e in eps for s in e["steps"]]
        print(f"== {backend} {cond}: episodes={len(eps)} calls={len(steps)}")
        print(" steps/ep", [e["n_steps"] for e in eps], "ep wall s", [e["episode_wall_s"] for e in eps])
        print(" wall/call mean %.1f median %.1f max %.1f" % (st.mean(s["wall_s"] for s in steps), st.median(s["wall_s"] for s in steps), max(s["wall_s"] for s in steps)))
        print(" structured_ok", sum(s["structured_ok"] for s in steps), "/", len(steps), " non-SUCCESS", [s["status"] for s in steps if s["status"] != "SUCCESS"])
        tools = [t for s in steps for t in s["tools_used"]]
        print(" tool events", {t: tools.count(t) for t in set(tools)})
        u = lambda k: sum((s["usage"].get(k) or 0) for s in steps)
        print(" usage in/out/think/cacheread", u("input_tokens"), u("output_tokens"), u("thinking_tokens"), u("cache_read_tokens"),
              " est prompt/reply tok", sum(s["est_prompt_tokens"] for s in steps), sum(s["est_reply_tokens"] for s in steps))
        for e in eps: print("  ", e["hunt"], "t%d" % e["trial"], e["score"], "contain", e["containment"], "gold_row_step", e["first_gold_row_step"])
