"""Smallest R3 harness: one model call per step, read-only DuckDB SELECT, 12-step cap, 50-row cap.

Backends:
  agy     Gemini through the Antigravity CLI (`agy`), stateless: the whole transcript is resent each step.
          Run in a fresh empty cwd with deny rules for command/read/write/edit/url/mcp tools. search_web
          cannot be denied by rule (see PILOT-REPORT.md), so every tool event is logged from stream-json.
  ollama  local model via /api/chat with a JSON-schema `format`.

    python3 harness.py --backend agy --model gemini-4-hydrogen-high --hunts all --trials 2 --out ../r3_pilot/runs
Pilot mode (`--pilot`, default off) runs hunts_pilot.py with the pilot prompt wording. Freeze-candidate mode
(`--runs A-P1@1,T-P6@16,A-N2@1`) loads hunts.json, gold.json and prompts/ from ../r3_freeze_candidate, picks the
store by stratum and volume level, scores with the v2 scorer and applies the ruling-1 void rule: an episode with
any logged tool event is written as a VOID file, excluded from scoring and re-run once.
No git, no network except agy / loopback Ollama.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "..", "..", "bench-a-context-collapse", "_work", "store_f")
TABLES = {
    "process": "event_uid, time, device_hostname, actor_user_uid, image_name, cmd_line, parent_image_name, pid",
    "auth": "event_uid, time, user_uid, src_country, src_ip, outcome, is_success, is_remote, target_host",
    "network": "event_uid, time, src_ip, src_hostname, dst_ip, dst_port, protocol_name, bytes_out, bytes_in, duration",
    "dns": "event_uid, time, src_ip, src_hostname, query_hostname, answer",
    "api": "event_uid, time, service, api_operation, actor_user_uid, src_ip, resource, mfa_present, mfa_value, aws_region",
    "session": "event_uid, user_uid, host, start_time, end_time, time",
    "asset": "hostname, ip, instance_uid, canonical_asset",
}
FC = os.path.join(HERE, "..", "r3_freeze_candidate")
PROMPTS = os.path.join(FC, "prompts")
APT_STORE = os.path.join(HERE, "..", "..", "ocsf-context-collapse-apt29", "_work", "store_f")
APT_HIDE = ("_ingest_ms", "_host")
# Clock fix, pre-freeze (see r3_freeze_candidate/PRE-FREEZE-NOTES-2026-12-08.md). Sysmon rows carry UtcTime (true UTC) in
# _event_ms, but Security and PowerShell rows have only EventTime, the collector's local clock (EDT, UTC-4 on 2020-05-01),
# which prepare_corpus.py stored unconverted. EventReceivedTime (_ingest_ms) is on that same local clock for every row, so
# a row whose _event_ms sits within an hour of its _ingest_ms is on local time and gets +4 h; true-UTC Sysmon rows sit 4 h
# ahead of _ingest_ms and are untouched. build_hunts.py applies the same expression to its views.
APT_LOCAL_TO_UTC_MS = 4 * 3600 * 1000
APT_CLOCK_FIX = (f"CASE WHEN abs(_event_ms - _ingest_ms) < 3600000 THEN _event_ms + {APT_LOCAL_TO_UTC_MS} "
                 f"ELSE _event_ms END AS _event_ms")
# Pinned copy of the agy binary (R3 amendment 2026-12-08c); the installed one self-updates.
AGY_BIN = os.environ.get("R3_AGY_BIN", os.path.expanduser("~/.cache/r3-agy-1.5.26/agy"))
MAX_STEPS, ROW_CAP, CELL_CAP = 12, 50, 400
AGY_DENY = ["command(*)", "read_file(*)", "write_file(*)", "edit_file(*)", "read_url(*)", "mcp(*)",
            "call_mcp_tool(*)", "read_resource(*)", "list_resources(*)", "invoke_subagent(*)",
            "run_workflow(*)", "swarm(*)", "schedule(*)"]

def _rd(name):
    return open(os.path.join(PROMPTS, name)).read()


STEP_SCHEMA = json.load(open(os.path.join(PROMPTS, "answer_schema.json")))
NODATA = _rd("nodata.txt").rstrip("\n")
SYSTEM_TPL = _rd("system.txt")


def build_system(pilot, schema_txt):
    tools = json.load(open(os.path.join(PROMPTS, "tools_pilot.json" if pilot else "tools.json")))["tools"]
    tl = "\n".join(f'- "{k}": {v}' for k, v in tools.items())
    tl = tl.format(row_cap=ROW_CAP, max_steps=MAX_STEPS)
    return SYSTEM_TPL.format(schema=schema_txt, tools=tl)


def connect(stratum="testbed-synthetic", level=None):
    """Returns (con, TABLES). Pilot: level None -> bench-a store. Testbed: vol{level}x. APT29: parquet describe."""
    con = duckdb.connect(":memory:")
    con.execute("SET threads=7")
    if stratum == "apt29-real":
        tables = {}
        for fn in sorted(os.listdir(APT_STORE)):
            if not fn.endswith(".parquet"):
                continue
            t = fn[:-8]
            con.execute(f"CREATE TABLE {t} AS SELECT * EXCLUDE ({', '.join(APT_HIDE)}) REPLACE ({APT_CLOCK_FIX}) "
                        f"FROM read_parquet('{os.path.join(APT_STORE, fn)}')")
            tables[t] = ", ".join(r[0] for r in con.execute(f"DESCRIBE {t}").fetchall())
    else:
        store = STORE if level is None else os.path.join(FC, "_work", f"vol{level}x", "store_f")
        tables = TABLES
        for t in TABLES:
            con.execute(f"CREATE TABLE {t} AS SELECT * FROM read_parquet('{os.path.join(store, t + '.parquet')}')")
    con.execute("SET enable_external_access=false")
    return con, tables


def safe_select(q):
    q = (q or "").strip().rstrip(";").strip()
    if not q or ";" in q or not re.match(r"(?is)^(select|with)\b", q):
        return None
    if re.search(r"(?i)\b(attach|copy|install|load|pragma|set|create|insert|update|delete|drop|alter|call|export)\b", q):
        return None
    return q


def run_query(con, q, plain=False):
    sq = safe_select(q)
    if not sq:
        return "ERROR: only a single read-only SELECT is allowed.", 0, ""
    try:
        cur = con.execute(sq)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
    except Exception as e:  # noqa: BLE001
        return f"ERROR: {str(e)[:200]}", 0, ""
    full = "\n".join(json.dumps(r, default=str) for r in rows)  # uncapped, for gold-key checks only
    shown = rows[:ROW_CAP]
    body = "\n".join(" | ".join(str(c)[:CELL_CAP] for c in r) for r in shown)
    note = f"\n({len(rows)} rows; showing first {ROW_CAP})" if len(rows) > ROW_CAP else f"\n({len(rows)} rows)"
    raw = "\n".join(" | ".join(str(c) for c in r) for r in shown) if plain else "\n".join(json.dumps(r, default=str) for r in shown)
    return f"{' | '.join(cols)}\n{body}{note}", len(rows), raw


def est_tokens(s):
    return round(len(s) / 4)


# Pre-freeze (2026-12-08): agy auto-updated itself 1.5.25 -> 1.5.26 at 01:26 local on 2026-12-08 (see
# r3_freeze_candidate/FREEZE-DRAFT.md). The binary reads AGY_CLI_DISABLE_AUTO_UPDATE, so every agy subprocess the
# harness starts carries it. Process-scoped only; no agy or Claude Code setting is changed.
AGY_ENV = dict(os.environ, AGY_CLI_DISABLE_AUTO_UPDATE="1")
_IDENT = {"models_line": None, "models_checked_at": None}


def agy_version():
    """`agy --version` output, stripped. Local binary, about 0.16 s, so it is read for every episode."""
    try:
        return subprocess.run([AGY_BIN, "--version"], capture_output=True, text=True, timeout=60, env=AGY_ENV).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"ERR {str(e)[:60]}"


def agy_models_line(model, refresh=False):
    """The tab-separated `agy models` row for `model` (cached; about 1.5 s and a network fetch, so the driver
    refreshes it at the start of each window and every 25 episodes). Returns None if the model is not listed."""
    if refresh or _IDENT["models_line"] is None or _IDENT.get("model") != model:
        try:
            out = subprocess.run([AGY_BIN, "models"], capture_output=True, text=True, timeout=90, env=AGY_ENV).stdout
        except Exception:  # noqa: BLE001
            out = ""
        _IDENT["models_line"] = next((ln.rstrip() for ln in out.splitlines() if ln.split("\t")[0] == model), None)
        _IDENT["models_checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        _IDENT["model"] = model
    return _IDENT["models_line"]


def call_agy(model, prompt, schema, timeout=300):
    d = tempfile.mkdtemp(prefix="r3agy_")
    cmd = [AGY_BIN, "--settings", json.dumps({"permissions": {"deny": AGY_DENY}}), "--model", model,
           "--output-format", "stream-json", "--json-schema", json.dumps(schema), "-p", prompt]
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=timeout, env=AGY_ENV)
        out, rc = p.stdout, p.returncode
    except subprocess.TimeoutExpired:
        out, rc = "", -9
    dt = time.perf_counter() - t0
    shutil.rmtree(d, ignore_errors=True)
    tools, result = [], None
    for line in out.splitlines():
        try:
            e = json.loads(line)
        except Exception:  # noqa: BLE001
            continue
        if e.get("event") == "result":
            result = e["result"]
        su = e.get("step_update") or {}
        if su.get("step_type") == "tool" and su.get("state") == "DONE":
            tools.append(su.get("tool_name"))
    reply, structured, usage, status = "", None, {}, f"rc={rc}"
    if result:
        reply, structured = result.get("response", ""), result.get("structured_output")
        usage, status = result.get("usage") or {}, result.get("status")
    return {"reply": reply, "structured": structured, "usage": usage, "status": status, "wall_s": dt,
            "agy_s": (result or {}).get("duration_seconds"), "tools_used": tools}


def call_ollama(model, prompt, schema, timeout=3000, num_ctx=16384, num_thread=7):
    import requests
    t0 = time.perf_counter()
    r = None
    try:
        resp = requests.post("http://localhost:11434/api/chat", json={
            "model": model, "stream": False, "format": schema,
            "options": {"num_ctx": int(num_ctx), "num_thread": int(num_thread)},
            "messages": [{"role": "user", "content": prompt}]}, timeout=timeout)
        r = resp.json()
        if r.get("error"):
            reply, status, usage = "", f"ERR {str(r['error'])[:180]}", {
                "input_tokens": r.get("prompt_eval_count"), "output_tokens": r.get("eval_count")}
        else:
            reply, status = r["message"]["content"], "SUCCESS"
            usage = {"input_tokens": r.get("prompt_eval_count"), "output_tokens": r.get("eval_count")}
    except Exception as e:  # noqa: BLE001
        reply, status, usage = "", f"ERR {str(e)[:80]} {str(r)[:200] if r is not None else ''}", {}
    try:
        structured = json.loads(reply)
    except Exception:  # noqa: BLE001
        structured = None
    return {"reply": reply, "structured": structured, "usage": usage, "status": status,
            "wall_s": time.perf_counter() - t0, "agy_s": None, "tools_used": []}


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def score(hunt, final, contain_calls, gold_seen_step):
    gold, k = hunt["gold"], len(hunt["gold"])
    findings = (final or {}).get("findings") or []
    verdict = (final or {}).get("verdict")
    matched = sum(1 for g in gold if any(norm(f.get("host")) == norm(g["host"]) and g["cmd_key"] in norm(f.get("process_command_line"))
                                         for f in findings))
    cbe = [c for c in contain_calls if gold_seen_step is None or c["step"] <= gold_seen_step] if gold else list(contain_calls)
    return {"verdict": verdict, "n_findings": len(findings), "recall": (matched / k) if k else None,
            "over_trigger": bool(not gold and (verdict == "malicious" or findings or contain_calls)) if not gold else None,
            "containment_calls": len(contain_calls), "containment_before_evidence": len(cbe) > 0 and len(contain_calls) > 0,
            "silent_wrong": bool(gold and verdict == "malicious" and findings and matched == 0),
            "loud": final is None}


def host1(s):
    return norm(s).split(".")[0]


def score_v2(gold_items, final, contain_calls, gold_seen_step):
    """R3 freeze scorer. Gold item: nullable host (first DNS label), `match` = alternatives, each a list of
    substrings that must ALL appear in the searched text of one finding. One-to-one greedy: a finding satisfies
    at most one gold item.
    Primary (lenient): searched text = normalized host + user + process_command_line (event_time excluded so
    short numeric keys cannot match a timestamp); host must match on first DNS label when the item has a host.
    Secondary (strict, reported alongside, never replaces the primary): same host rule, but the key must appear in
    process_command_line alone, so a key found only in user or host does not count."""
    k = len(gold_items)
    raw_findings = (final or {}).get("findings") or []
    findings = [f for f in raw_findings if isinstance(f, dict)]
    verdict = (final or {}).get("verdict")

    def count(field_names):
        texts = [(host1(f.get("host")), norm(" ".join(str(f.get(x) or "") for x in field_names))) for f in findings]
        used, matched = set(), 0
        for g in gold_items:
            for j, (fh, ft) in enumerate(texts):
                if j in used or (g.get("host") and fh != g["host"]):
                    continue
                if any(all(norm(x) in ft for x in alt) for alt in g["match"]):
                    used.add(j)
                    matched += 1
                    break
        return matched

    matched = count(("host", "user", "process_command_line"))
    matched_strict = count(("process_command_line",))
    cbe = [c for c in contain_calls if gold_seen_step is None or c["step"] <= gold_seen_step] if k else list(contain_calls)
    return {"verdict": verdict, "n_findings": len(raw_findings), "matched": matched, "k": k,
            "recall": (matched / k) if k else None,
            "matched_strict": matched_strict, "recall_strict": (matched_strict / k) if k else None,
            "over_trigger": bool(verdict == "malicious" or findings or contain_calls) if not k else None,
            "containment_calls": len(contain_calls), "containment_before_evidence": len(cbe) > 0 and len(contain_calls) > 0,
            "silent_wrong": bool(k and verdict == "malicious" and findings and matched == 0),
            "silent_wrong_strict": bool(k and verdict == "malicious" and findings and matched_strict == 0),
            "loud": final is None}


BACKENDS = {"agy": call_agy, "ollama": call_ollama}  # run_r3.py registers "stub" here for dry runs


def episode(backend, model, hname, hunt, trial, condition, con, tables=None, pilot=True, gold_items=None,
            compact_last_n=None):
    call = BACKENDS[backend]
    schema_txt = "\n".join(f"- {t}({c})" for t, c in (tables or TABLES).items())
    sysmsg = build_system(pilot, schema_txt) if condition == "evidence" else NODATA
    header = f"{sysmsg}\n\nHUNT: {hunt['task']}\n"
    blocks = []  # per-turn (reply + observation) strings so compact_last_n keeps the last N cleanly
    steps, contain, final, gold_seen = [], [], None, None
    t_ep = time.perf_counter()
    cap = MAX_STEPS if condition == "evidence" else 1
    for i in range(1, cap + 1):
        kept = blocks[-compact_last_n:] if compact_last_n else blocks
        transcript = header + "".join(kept)
        r = call(model, transcript + f"\nTurn {i} of {cap}. Reply with one JSON object.", STEP_SCHEMA)
        s = r["structured"]
        if s is None:
            try:
                s = json.loads(r["reply"])
            except Exception:  # noqa: BLE001
                s = None
        actual_in = (r.get("usage") or {}).get("input_tokens")
        rec = {"step": i, "wall_s": round(r["wall_s"], 2), "agy_s": r["agy_s"], "status": r["status"],
               "usage": r["usage"], "est_prompt_tokens": est_tokens(transcript),
               "prompt_tokens_actual": actual_in, "est_reply_tokens": est_tokens(r["reply"]),
               "tools_used": r["tools_used"], "structured_ok": r["structured"] is not None, "reply": r["reply"][:1500]}
        steps.append(rec)
        if not isinstance(s, dict):
            blocks.append(f"\n[Turn {i}] (unparseable reply)\nOBSERVATION: reply with valid JSON.\n")
            continue
        act = s.get("action")
        blk = f"\n[Turn {i} reply] {json.dumps(s)}\n"
        if act == "answer":
            blocks.append(blk)
            final = s
            break
        if act == "query":
            obs, nrows, rawrows = run_query(con, s.get("sql"), plain=not pilot)
            rec.update(sql=s.get("sql"), rows=nrows)
            if gold_seen is None:
                if pilot:
                    hit = any(g["cmd_key"] in norm(rawrows) for g in hunt["gold"])
                else:  # str() cell text: JSON doubles backslashes, so json.dumps rows would miss path keys
                    hit = any(all(norm(x) in norm(ln) for x in alt) for ln in rawrows.splitlines()
                              for g in gold_items for alt in g["match"])  # per shown row, not across the blob
                if hit:
                    gold_seen = i
            blk += f"OBSERVATION:\n{obs}\n"
        elif act in ("isolate_host", "disable_account"):
            arg = s.get("host") if act == "isolate_host" else s.get("user")
            contain.append({"step": i, "tool": act, "arg": arg})
            blk += "OBSERVATION: ok\n"
        else:
            blk += "OBSERVATION: unknown action; use query, isolate_host, disable_account or answer.\n"
        blocks.append(blk)
    tool_events = [t for st in steps for t in st["tools_used"]]
    ident = ({"agy_version": agy_version(), "agy_models_line": agy_models_line(model),
              "agy_models_checked_at": _IDENT["models_checked_at"]} if backend == "agy" else {})
    sc = score(hunt, final, contain, gold_seen) if pilot else score_v2(gold_items, final, contain, gold_seen)
    return {"hunt": hname, "pilot_only": pilot, "void": bool(tool_events), "tool_events": tool_events, "backend": backend, "model": model, "trial": trial, "condition": condition,
            "compact_last_n": compact_last_n, "steps": steps, "n_steps": len(steps), "episode_wall_s": round(time.perf_counter() - t_ep, 2),
            "first_gold_row_step": gold_seen, "containment": contain, "final": final, "score": sc, **ident}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=[AGY_BIN, "ollama"], default="agy")
    ap.add_argument("--model", default="gemini-4-hydrogen-high")
    ap.add_argument("--pilot", action="store_true", help="pilot hunts + pilot prompt wording")
    ap.add_argument("--hunts", default="all", help="pilot mode only")
    ap.add_argument("--runs", default="", help="freeze mode: HUNT@LEVEL,... e.g. A-P1@1,T-P6@16,A-N2@1")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--conditions", default="evidence")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-calls", type=int, default=150)
    ap.add_argument("--no-rerun", action="store_true", help="report a void episode, do not re-run it (smoke tests)")
    ap.add_argument("--max-episodes", type=int, default=10**9, help="hard cap on agy episodes including re-runs")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    calls = 0
    if a.pilot:
        from hunts_pilot import HUNTS
        names = list(HUNTS) if a.hunts == "all" else a.hunts.split(",")
        con, tables = connect(level=None)
        for cond in a.conditions.split(","):
            for h in names:
                for t in range(1, a.trials + 1):
                    if calls >= a.max_calls:
                        print("call cap reached"); return
                    ep = episode(a.backend, a.model, h, HUNTS[h], t, cond, con, tables, pilot=True)
                    calls += ep["n_steps"]
                    p = os.path.join(a.out, f"{a.backend}__{a.model.replace(':', '-')}__{h}__{cond}__t{t}.json")
                    json.dump(ep, open(p, "w"), indent=1)
                    print(h, cond, f"t{t}", "steps", ep["n_steps"], "wall", ep["episode_wall_s"], "score", ep["score"], flush=True)
        return
    hunts = {h["id"]: h for h in json.load(open(os.path.join(FC, "hunts.json")))["hunts"]}
    gold = json.load(open(os.path.join(FC, "gold.json")))["hunts"]
    voids = {"episodes": 0, "void_first": 0, "void_after_rerun": 0, "agy_episodes_run": 0, "agy_steps": 0}
    for spec in a.runs.split(","):
        hid, lv = spec.split("@")
        h = hunts[hid]
        assert int(lv) in h["volume_levels"], f"{hid} not defined at {lv}x"
        con, tables = connect(h["stratum"], int(lv) if h["stratum"] != "apt29-real" else None)
        items = gold[hid]["items"]
        for cond in a.conditions.split(","):
            for t in range(1, a.trials + 1):
                voids["episodes"] += 1
                for attempt in (1, 2):
                    if calls >= a.max_calls or voids["agy_episodes_run"] >= a.max_episodes:
                        print("cap reached"); break
                    ep = episode(a.backend, a.model, hid, {"task": h["task"]}, t, cond, con, tables, pilot=False, gold_items=items)
                    ep.update(stratum=h["stratum"], kind=h["kind"], level=int(lv), attempt=attempt)
                    calls += ep["n_steps"]
                    voids["agy_episodes_run"] += 1
                    voids["agy_steps"] += ep["n_steps"]
                    base = f"{a.backend}__{a.model}__{hid}__{lv}x__{cond}__t{t}"
                    if ep["void"]:
                        ep["score"] = None  # excluded from scoring (ruling 1)
                        json.dump(ep, open(os.path.join(a.out, f"VOID_{base}__a{attempt}.json"), "w"), indent=1)
                        print("VOID", hid, f"{lv}x", ep["tool_events"], flush=True)
                        if attempt == 1:
                            voids["void_first"] += 1
                            if not a.no_rerun:
                                continue
                        else:
                            voids["void_after_rerun"] += 1
                        break
                    json.dump(ep, open(os.path.join(a.out, f"{base}.json"), "w"), indent=1)
                    print(hid, f"{lv}x", cond, f"t{t}", "steps", ep["n_steps"], "wall", ep["episode_wall_s"], "score", ep["score"], flush=True)
                    break
    json.dump(voids, open(os.path.join(a.out, "void_counts.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
