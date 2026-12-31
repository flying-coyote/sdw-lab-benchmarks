"""R3 Option E pre-run check: ONE 32k-context step-12 call on gemma4:26b with a 5 s swap guard.

NOT SCORED, NOT FOR THE RECORD. Replays the exact A-P1 1x Gemini-arm transcript from probe.py
through step 12, calls Ollama /api/chat once with num_ctx=32768 and num_thread=7, and monitors
SwapUsed every 5 seconds. If SwapUsed exceeds 4096 MiB, it immediately logs SWAP_LIMIT_EXCEEDED
and exits with code 2 so the host never thrashes.
"""
import glob
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.expanduser("~/sdw-lab-benchmarks/ai-analyst-preregs/r3_harness"))
import harness as H  # noqa: E402
import requests  # noqa: E402

OUT = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(OUT, "probe_32k_gemma4_26b.jsonl")
RUN = os.path.expanduser("~/sdw-lab-benchmarks/ai-analyst-preregs/r3_run")
HUNTS = {h["id"]: h for h in json.load(open(os.path.join(H.FC, "hunts.json")))["hunts"]}

MODEL = "gemma4:26b"
MODEL_DIGEST = "001e5dafc3c7"
OLLAMA_VERSION = "0.40.18"
NUM_CTX = 32768
NUM_THREAD = 7
TIMEOUT_S = 3000
SWAP_LIMIT_MIB = 4096


def read_meminfo_mib():
    vals = {}
    with open("/proc/meminfo", "r", encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 2:
                vals[parts[0].rstrip(":")] = int(parts[1]) / 1024.0
    swap_used = vals.get("SwapTotal", 0.0) - vals.get("SwapFree", 0.0)
    mem_avail = vals.get("MemAvailable", 0.0)
    return swap_used, mem_avail


def build_prompt(hid="A-P1", lv=1, want_step=12):
    f = sorted(glob.glob(f"{RUN}/agy__*__{hid}__{lv}x__evidence__t1.json"))[0]
    ep = json.load(open(f))
    h = HUNTS[hid]
    con, tables = H.connect(h["stratum"], None if h["stratum"] == "apt29-real" else lv)
    schema_txt = "\n".join(f"- {t}({c})" for t, c in tables.items())
    tr = f"{H.build_system(False, schema_txt)}\n\nHUNT: {h['task']}\n"
    for i, st_ in enumerate(ep["steps"], 1):
        if i == want_step:
            return tr + f"\nTurn {i} of 12. Reply with one JSON object.", os.path.basename(f)
        try:
            s = json.loads(st_["reply"])
        except Exception:
            s = {"action": "query", "sql": st_.get("sql")}
        tr += f"\n[Turn {i} reply] {json.dumps(s)}\n"
        if st_.get("sql"):
            obs, _, _ = H.run_query(con, st_["sql"], plain=True)
            tr += f"OBSERVATION:\n{obs}\n"
    return tr + f"\nTurn {want_step} of 12. Reply with one JSON object.", os.path.basename(f)


def write_rec(rec):
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
        f.flush()
    print(json.dumps(rec), flush=True)


def main():
    prompt, source_ep = build_prompt("A-P1", 1, 12)
    swap_before, avail_before = read_meminfo_mib()
    load_before = os.getloadavg()[0]
    stats = {"peak_swap_mb": swap_before, "min_mem_avail_mb": avail_before, "aborted_swap": False}
    stop_evt = threading.Event()
    result_box = {"resp": None, "err": None, "wall_s": None}

    def monitor():
        while not stop_evt.is_set():
            sw, av = read_meminfo_mib()
            if sw > stats["peak_swap_mb"]:
                stats["peak_swap_mb"] = sw
            if av < stats["min_mem_avail_mb"]:
                stats["min_mem_avail_mb"] = av
            if sw > SWAP_LIMIT_MIB:
                stats["aborted_swap"] = True
                write_rec({
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "model": MODEL,
                    "model_digest": MODEL_DIGEST,
                    "ollama_version": OLLAMA_VERSION,
                    "hunt": "A-P1",
                    "step": 12,
                    "num_ctx": NUM_CTX,
                    "num_thread": NUM_THREAD,
                    "status": "SWAP_LIMIT_EXCEEDED",
                    "peak_swap_mb": round(stats["peak_swap_mb"], 1),
                    "min_mem_avail_mb": round(stats["min_mem_avail_mb"], 1),
                    "swap_limit_mb": SWAP_LIMIT_MIB,
                    "err": f"SwapUsed {sw:.1f} MiB exceeded {SWAP_LIMIT_MIB} MiB limit",
                })
                os._exit(2)
            stop_evt.wait(5.0)

    def do_call():
        t0 = time.perf_counter()
        try:
            resp = requests.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": MODEL,
                    "stream": False,
                    "format": H.STEP_SCHEMA,
                    "options": {"num_ctx": NUM_CTX, "num_thread": NUM_THREAD},
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=TIMEOUT_S,
            )
            result_box["resp"] = resp.json()
        except Exception as e:  # noqa: BLE001
            result_box["err"] = f"{type(e).__name__}: {e}"
        finally:
            result_box["wall_s"] = time.perf_counter() - t0
            stop_evt.set()

    print(
        f"START 32k step-12 check: model={MODEL} digest={MODEL_DIGEST} num_ctx={NUM_CTX} "
        f"num_thread={NUM_THREAD} est_prompt_tokens={H.est_tokens(prompt)} "
        f"swap_before_mb={swap_before:.1f} avail_before_mb={avail_before:.1f} load_before={load_before:.2f}",
        flush=True,
    )
    mt = threading.Thread(target=monitor, daemon=True)
    mt.start()
    ct = threading.Thread(target=do_call)
    ct.start()
    ct.join()
    stop_evt.set()
    mt.join(timeout=2.0)

    load_after = os.getloadavg()[0]
    r = result_box["resp"] or {}
    err = result_box["err"] or r.get("error")
    pec = r.get("prompt_eval_count")
    ec = r.get("eval_count")
    fit_s = round(49 + 0.037 * pec, 2) if isinstance(pec, (int, float)) else None
    ratio = round(result_box["wall_s"] / fit_s, 3) if (fit_s and result_box["wall_s"]) else None
    rec = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model": MODEL,
        "model_digest": MODEL_DIGEST,
        "ollama_version": OLLAMA_VERSION,
        "source_episode": source_ep,
        "hunt": "A-P1",
        "level": 1,
        "step": 12,
        "num_ctx": NUM_CTX,
        "num_thread": NUM_THREAD,
        "wall_s": round(result_box["wall_s"], 2) if result_box["wall_s"] is not None else None,
        "est_prompt_tokens": H.est_tokens(prompt),
        "prompt_eval_count": pec,
        "eval_count": ec,
        "load_s": round(r.get("load_duration", 0) / 1e9, 2),
        "prompt_eval_s": round(r.get("prompt_eval_duration", 0) / 1e9, 2),
        "eval_s": round(r.get("eval_duration", 0) / 1e9, 2),
        "fit_s": fit_s,
        "wall_over_fit": ratio,
        "swap_before_mb": round(swap_before, 1),
        "peak_swap_mb": round(stats["peak_swap_mb"], 1),
        "avail_before_mb": round(avail_before, 1),
        "min_mem_avail_mb": round(stats["min_mem_avail_mb"], 1),
        "loadavg_before": round(load_before, 2),
        "loadavg_after": round(load_after, 2),
        "status": "ERROR" if err else "OK",
        "err": err,
    }
    write_rec(rec)
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
