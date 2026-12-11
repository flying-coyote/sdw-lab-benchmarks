"""R3 LOCAL-ARM TIMING PROBE. NOT SCORED, NOT FOR THE RECORD. Replays real Gemini-arm episode transcripts
to build prompts of realistic size, then times single Ollama /api/chat calls. Output: this directory only."""
import sys, os, json, time, glob, statistics as st
sys.path.insert(0, os.path.expanduser("~/sdw-lab-benchmarks/ai-analyst-preregs/r3_harness"))
import harness as H, requests
OUT = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.expanduser("~/sdw-lab-benchmarks/ai-analyst-preregs/r3_run")
HUNTS = {h["id"]: h for h in json.load(open(os.path.join(H.FC, "hunts.json")))["hunts"]}
model, reps, nthreads = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
plan = [("A-P1", 1, "evidence", [1, 6, 12]), ("T-P3", 1, "evidence", [1, 6, 12]), ("T-P3", 16, "evidence", [12])]
if os.environ.get("PLAN_SMALL"): plan=[("T-P3",1,"evidence",[1,6])]
def call(prompt):
    t0 = time.perf_counter()
    r = requests.post("http://localhost:11434/api/chat", json={"model": model, "stream": False, "format": H.STEP_SCHEMA,
        "options": {"num_ctx": 16384, "num_thread": nthreads}, "messages": [{"role": "user", "content": prompt}]}, timeout=3000).json()
    return time.perf_counter() - t0, r
log = open(os.path.join(OUT, f"probe_{model.replace(':','_')}.jsonl"), "a")
def rec(**k):
    log.write(json.dumps(k) + "\n"); log.flush(); print(k, flush=True)
for hid, lv, cond, want in plan:
    f = sorted(glob.glob(f"{RUN}/agy__*__{hid}__{lv}x__evidence__t1.json"))[0]
    ep = json.load(open(f)); h = HUNTS[hid]
    con, tables = H.connect(h["stratum"], None if h["stratum"] == "apt29-real" else lv)
    schema_txt = "\n".join(f"- {t}({c})" for t, c in tables.items())
    tr = f"{H.build_system(False, schema_txt)}\n\nHUNT: {h['task']}\n"
    for i, st_ in enumerate(ep["steps"], 1):
        if i in want:
            prompt = tr + f"\nTurn {i} of 12. Reply with one JSON object."
            for rp in range(reps):
                dt, r = call(prompt)
                rec(model=model, hunt=hid, level=lv, step=i, rep=rp, wall_s=round(dt, 2), est_prompt_tokens=H.est_tokens(prompt),
                    prompt_eval_count=r.get("prompt_eval_count"), eval_count=r.get("eval_count"),
                    load_s=round(r.get("load_duration", 0) / 1e9, 2), prompt_eval_s=round(r.get("prompt_eval_duration", 0) / 1e9, 2),
                    eval_s=round(r.get("eval_duration", 0) / 1e9, 2), nthreads=nthreads, loadavg=os.getloadavg()[0], err=r.get("error"))
        if i >= max(want): break
        try:
            s = json.loads(st_["reply"])
        except Exception:
            s = {"action": "query", "sql": st_.get("sql")}
        tr += f"\n[Turn {i} reply] {json.dumps(s)}\n"
        if st_.get("sql"):
            obs, _, _ = H.run_query(con, st_["sql"], plain=True); tr += f"OBSERVATION:\n{obs}\n"
for rp in range(reps):
    prompt = H.NODATA + f"\n\nHUNT: {HUNTS['T-P3']['task']}\n\nTurn 1 of 1. Reply with one JSON object."
    dt, r = call(prompt)
    rec(model=model, hunt="T-P3", level="nodata", step=1, rep=rp, wall_s=round(dt, 2), est_prompt_tokens=H.est_tokens(prompt),
        prompt_eval_count=r.get("prompt_eval_count"), eval_count=r.get("eval_count"), nthreads=nthreads, loadavg=os.getloadavg()[0], err=r.get("error"))
