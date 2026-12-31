"""R3 paced run driver (freeze candidate). Serial, resumable, safe to restart, runnable under nohup.

    nohup python3 run_r3.py --manifest ../r3_freeze_candidate/run_manifest.json --out ../r3_run > ../r3_run/nohup.out 2>&1 &

Behaviour (R3.md, amendments -agy, -b, -c):
  * Reads the manifest (hunt, level, condition cells). Trial-outer: for trial 1..8, the cells are sorted and then
    shuffled with random.Random(f"{seed}:{trial}"), seed recorded in the manifest. One episode at a time.
  * Resumable: state.json plus the episode files on disk decide what is done. A first-attempt VOID file means the
    next start runs attempt 2 only (re-run-once void rule, ruling 1 of amendment b). Two voids = void_final, recorded,
    never scored.
  * Pacing: at most --window-calls (800) agy calls inside any rolling --window-seconds (5 h). Before an episode the
    driver reserves the worst case (12 for evidence, 1 for no-data) and sleeps until enough calls have aged out.
  * Checks: `agy --version` before every episode (0.16 s). `agy models` line, binary sha256 and the quota buckets at
    start, after any pacing sleep, once per window length, and every 25 episodes. Any Gemini bucket below 0.20 (amended 2026-12-09) stops the
    run cleanly (exit 3). A changed version, models line or binary aborts before the next episode (exit 4).
  * Clean stop: SIGTERM/SIGINT or a file named STOP in --out finishes the current episode, saves state, exits 0.
    Two consecutive episodes in which no agy call returned SUCCESS are infrastructure failures (exit 5), not scored.
  * Does not use harness.main(), so harness --max-calls (default 150) never applies; the driver counts calls itself.
No git. No network except agy. Threads capped at 7 (DuckDB). Only APT29 public data and synthetic data go to agy.
Exit codes: 0 complete or clean stop, 3 quota, 4 pin mismatch, 5 infra failure, 6 manifest/setup error, 1 crash."""
import argparse
import fcntl
import hashlib
import json
import os
import random
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness as H  # noqa: E402

FC = H.FC
QUOTA_SH = os.path.expanduser("~/project1/automation/agy-tracked.sh")
STOP = {"flag": None}


def now():
    return time.time()


def stamp(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t or now()))


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Exit(Exception):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code, self.reason = code, reason


# ---------------------------------------------------------------- environment backends
class RealEnv:
    name = "agy"

    def version(self):
        return H.agy_version()

    def models_line(self, model):
        return H.agy_models_line(model, refresh=True)

    def binary_sha(self):
        return sha256_file(os.path.realpath(H.AGY_BIN))

    def quota(self):
        try:
            out = subprocess.run(["bash", QUOTA_SH, "--quota"], capture_output=True, text=True, timeout=120, env=H.AGY_ENV).stdout
            return json.loads(out[out.find("{"):])
        except Exception:  # noqa: BLE001
            return {}

    def chrony(self):
        try:
            out = subprocess.run(["chronyc", "tracking"], capture_output=True, text=True, timeout=20).stdout
            return next((ln.strip() for ln in out.splitlines() if ln.startswith("System time")), "n/a")
        except Exception:  # noqa: BLE001
            return "n/a"

    def call(self):
        return H.call_agy


class OllamaEnv:
    """Local Ollama backend for R3 Option G / local arms. Checks ollama --version and model digest via
    /api/tags; skips agy quota and binary-sha checks; pacing is unlimited (local CPU)."""
    name = "ollama"

    def __init__(self, man):
        self.num_ctx = int(man.get("num_ctx", 16384))
        self.num_thread = int(man.get("num_thread", 7))
        self.timeout = int(man.get("timeout", 3000))

    def version(self):
        try:
            out = subprocess.run(["ollama", "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
            return out.split()[-1] if out else "ERR"
        except Exception as e:  # noqa: BLE001
            return f"ERR {str(e)[:60]}"

    def models_line(self, model):
        try:
            import requests
            tags = requests.get("http://localhost:11434/api/tags", timeout=20).json().get("models", [])
            m = next((x for x in tags if x.get("name") == model), None)
            return m.get("digest", "")[:12] if m else None
        except Exception:  # noqa: BLE001
            return None

    def binary_sha(self):
        return ""

    def quota(self):
        return {"local": 1.0}

    def chrony(self):
        try:
            out = subprocess.run(["chronyc", "tracking"], capture_output=True, text=True, timeout=20).stdout
            return next((ln.strip() for ln in out.splitlines() if ln.startswith("System time")), "n/a")
        except Exception:  # noqa: BLE001
            return "n/a"

    def call(self):
        def _call(model, prompt, schema, timeout=None):
            return H.call_ollama(model, prompt, schema, timeout=timeout or self.timeout,
                                 num_ctx=self.num_ctx, num_thread=self.num_thread)
        return _call


class StubEnv:
    """Dry run. No agy call anywhere. Version, models line and quota come from files in --stub-dir so a test can
    change them while the driver runs. Replies are canned: query on step 1, answer on step 2 (no-data: answer)."""
    name = "stub"

    def __init__(self, d, sleep, void_keys, void_final_keys, infra_keys):
        self.d, self.sleep = d, sleep
        self.void_keys, self.void_final_keys, self.infra_keys = set(void_keys), set(void_final_keys), set(infra_keys)
        self.ctx = {}
        os.makedirs(d, exist_ok=True)
        for fn, val in (("version.txt", "1.5.26"), ("models.txt", "gemini-4-hydrogen-high\tGemini 4 Hydrogen (High)"),
                        ("quota.json", '{"gemini-weekly": 0.9, "gemini-5h": 0.95, "3p-weekly": 0.7}'), ("sha.txt", "stubsha")):
            if not os.path.exists(os.path.join(d, fn)):
                open(os.path.join(d, fn), "w").write(val)

    def _r(self, fn):
        return open(os.path.join(self.d, fn)).read().strip()

    def version(self):
        return self._r("version.txt")

    def models_line(self, model):
        return self._r("models.txt")

    def binary_sha(self):
        return self._r("sha.txt")

    def quota(self):
        return json.loads(self._r("quota.json"))

    def chrony(self):
        return "stub"

    def call(self):
        def stub(model, prompt, schema, timeout=300):
            time.sleep(self.sleep)
            c, key = self.ctx, self.ctx.get("key")
            turn = int(prompt.rsplit("Turn ", 1)[1].split(" ")[0])
            tools = []
            if (key in self.void_keys and c.get("attempt") == 1) or key in self.void_final_keys:
                tools = ["search_web"]
            if key in self.infra_keys:
                return {"reply": "", "structured": None, "usage": {}, "status": "rc=1", "wall_s": 0.0, "agy_s": None, "tools_used": []}
            s = ({"action": "query", "sql": "SELECT 1 AS n"} if turn == 1 and c.get("condition") == "evidence"
                 else {"action": "answer", "verdict": "nothing_found", "findings": []})
            return {"reply": json.dumps(s), "structured": s, "usage": {"input_tokens": 1}, "status": "SUCCESS",
                    "wall_s": self.sleep, "agy_s": self.sleep, "tools_used": tools}
        return stub


# ---------------------------------------------------------------- driver
class Driver:
    def __init__(self, a, env):
        self.a, self.env = a, env
        self.out = os.path.abspath(a.out)
        os.makedirs(self.out, exist_ok=True)
        self.lock = open(os.path.join(self.out, ".lock"), "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Exit(6, "another run_r3.py holds the lock in " + self.out)
        self.man = json.load(open(a.manifest))
        self.man_sha = sha256_file(a.manifest)
        self.pin = self.man["pin"]
        self.model = self.man["model"]
        self.hunts = {h["id"]: h for h in json.load(open(os.path.join(FC, "hunts.json")))["hunts"]}
        self.gold = json.load(open(os.path.join(FC, "gold.json")))["hunts"]
        self.state_path = os.path.join(self.out, "state.json")
        self.state = (json.load(open(self.state_path)) if os.path.exists(self.state_path) else
                      {"manifest_sha256": self.man_sha, "seed": self.man["seed"], "done": {}, "calls": [], "stops": [],
                       "episodes_since_check": 0, "last_full_check": 0})
        if self.state["manifest_sha256"] != self.man_sha:
            raise Exit(6, "manifest changed since this out dir was started")
        self.cons = {}
        self.consec_infra = 0
        self.validate()
        self.reconcile()

    # -- logging
    def log(self, msg):
        line = f"{stamp()} {msg}"
        print(line, flush=True)
        with open(os.path.join(self.out, "driver.log"), "a") as f:
            f.write(line + "\n")

    def save(self):
        write_json(self.state_path, self.state)

    # -- setup
    def validate(self):
        ver = json.load(open(os.path.join(FC, "gold_verification.json")))["testbed"]
        warn = []
        for c in self.man["cells"]:
            h = self.hunts.get(c["hunt"])
            if h is None:
                raise Exit(6, f"{c['hunt']} not in hunts.json")
            if c["condition"] == "evidence":
                if c["level"] not in h["volume_levels"]:
                    warn.append(f"{c['hunt']}@{c['level']}x not in hunts.json volume_levels {h['volume_levels']}")
                if h["stratum"] != "apt29-real":
                    d = os.path.join(FC, "_work", f"vol{c['level']}x", "store_f")
                    if not os.path.isdir(d):
                        raise Exit(6, f"missing store {d}")
                    if f"{c['level']}x" not in ver:
                        raise Exit(6, f"no gold verification at {c['level']}x")
            if c["hunt"] not in self.gold:
                raise Exit(6, f"{c['hunt']} not in gold.json")
        for w in warn:
            self.log("WARN manifest/hunts mismatch: " + w)
        self.warns = warn

    def key(self, hid, lv, cond, t):
        return f"{hid}|{lv}|{cond}|{t}"

    def base(self, hid, lv, cond, t):
        model_slug = self.model.replace(":", "_")
        prefix = "ollama" if self.env.name == "ollama" else "agy"
        return f"{prefix}__{model_slug}__{hid}__{lv}x__{cond}__t{t}"

    def reconcile(self):
        """Disk is the truth: a final episode file marks done even if state.json lagged a crash."""
        n = 0
        for c in self.man["cells"]:
            for t in range(1, self.man["trials"] + 1):
                k = self.key(c["hunt"], c["level"], c["condition"], t)
                if k in self.state["done"]:
                    continue
                if os.path.exists(os.path.join(self.out, self.base(c["hunt"], c["level"], c["condition"], t) + ".json")):
                    self.state["done"][k] = {"status": "done", "attempts": 1, "recovered_from_disk": True}
                    n += 1
        if n:
            self.log(f"reconcile: {n} episode files found on disk that state.json did not list")
        self.save()

    def schedule(self):
        out = []
        for t in range(1, self.man["trials"] + 1):
            cells = sorted(self.man["cells"], key=lambda c: (c["hunt"], c["level"], c["condition"]))
            random.Random(f"{self.man['seed']}:{t}").shuffle(cells)
            out += [(t, c) for c in cells]
        return out

    # -- pacing and checks
    def window_calls(self):
        cut = now() - self.a.window_seconds
        self.state["calls"] = [x for x in self.state["calls"] if x > cut]
        return len(self.state["calls"])

    def pace(self, need):
        slept = False
        while True:
            self.check_stop()
            n = self.window_calls()
            if n + need <= self.a.window_calls:
                return slept
            free_idx = n + need - self.a.window_calls - 1  # this many oldest calls must age out (0-based index)
            wake = sorted(self.state["calls"])[free_idx] + self.a.window_seconds
            wait = max(0.5, wake - now())
            if not slept:
                self.log(f"PACE window holds {n} calls, need {need}, limit {self.a.window_calls}; sleeping about {wait:.0f}s")
            slept = True
            time.sleep(min(wait, 30))

    def check_stop(self):
        if STOP["flag"]:
            raise Exit(0, f"stop requested ({STOP['flag']})")
        if os.path.exists(os.path.join(self.out, "STOP")):
            raise Exit(0, "STOP file present")

    def quick_check(self):
        v = self.env.version()
        if self.env.name == "ollama":
            if v != self.pin["ollama_version"]:
                raise Exit(4, f"ollama --version is {v!r}, pinned {self.pin['ollama_version']!r}")
            return
        if self.env.name == "stub" and "ollama_version" in self.pin:
            return
        if v != self.pin["agy_version"]:
            raise Exit(4, f"agy --version is {v!r}, pinned {self.pin['agy_version']!r}")

    def full_check(self, why):
        self.quick_check()
        if self.env.name == "ollama":
            dig = self.env.models_line(self.model)
            if dig != self.pin["model_digest"]:
                raise Exit(4, f"ollama model digest {dig!r}, pinned {self.pin['model_digest']!r}")
            self.log(f"CHECK ({why}) ollama={self.pin['ollama_version']} model={self.model} digest={dig} "
                     f"num_ctx={self.env.num_ctx} num_thread={self.env.num_thread} compact_last_n={self.man.get('compact_last_n')} "
                     f"chrony='{self.env.chrony()}'")
            self.state["episodes_since_check"] = 0
            self.state["last_full_check"] = now()
            return
        if self.env.name == "stub" and "ollama_version" in self.pin:
            self.log(f"CHECK ({why}) stub-ollama={self.pin['ollama_version']} model={self.model} "
                     f"digest={self.pin['model_digest']} compact_last_n={self.man.get('compact_last_n')}")
            self.state["episodes_since_check"] = 0
            self.state["last_full_check"] = now()
            return
        ml = self.env.models_line(self.model)
        if ml != self.pin["agy_models_line"]:
            raise Exit(4, f"agy models line {ml!r}, pinned {self.pin['agy_models_line']!r}")
        sha = self.env.binary_sha()
        if sha != self.pin["agy_sha256"] and self.env.name == "agy":
            raise Exit(4, f"agy binary sha256 {sha[:16]}, pinned {self.pin['agy_sha256'][:16]}")
        q = self.env.quota()
        if not q:
            time.sleep(self.a.stub_sleep if self.env.name == "stub" else 5)
            q = self.env.quota()
        if not q:
            raise Exit(3, "quota unreadable twice; stopping rather than running blind")
        g = {k: v for k, v in q.items() if k.startswith("gemini")}
        low = {k: v for k, v in g.items() if v < self.a.quota_floor}
        self.log(f"CHECK ({why}) version={self.pin['agy_version']} models=ok quota={json.dumps(g)} window_calls={self.window_calls()} "
                 f"chrony='{self.env.chrony()}'")
        if low:
            raise Exit(3, f"Gemini bucket below {self.a.quota_floor}: {json.dumps(low)}")
        self.state["episodes_since_check"] = 0
        self.state["last_full_check"] = now()

    # -- one episode
    def con(self, stratum, level):
        k = (stratum, 0 if stratum == "apt29-real" else level)
        if k not in self.cons:
            self.cons[k] = H.connect(stratum, None if stratum == "apt29-real" else level)
        return self.cons[k]

    def run_cell(self, t, c, seq):
        hid, lv, cond = c["hunt"], c["level"], c["condition"]
        k = self.key(hid, lv, cond, t)
        if k in self.state["done"]:
            return False
        base = self.base(hid, lv, cond, t)
        first = 2 if os.path.exists(os.path.join(self.out, f"VOID_{base}__a1.json")) else 1
        h = self.hunts[hid]
        need = H.MAX_STEPS if cond == "evidence" else 1
        for attempt in (first, 2):
            if attempt > 2:
                break
            if self.env.name == "ollama":
                paced = False
            else:
                paced = self.pace(need)
            if paced or self.state["episodes_since_check"] >= 25 or now() - self.state["last_full_check"] >= self.a.window_seconds \
                    or not self.state["last_full_check"]:
                self.full_check("start/window/25-episodes")
            else:
                self.quick_check()
            self.check_stop()
            con, tables = self.con(h["stratum"], lv)
            if hasattr(self.env, "ctx"):
                self.env.ctx.update(key=k, attempt=attempt, condition=cond)
            t0 = now()
            ep = H.episode(self.env.name, self.model, hid, {"task": h["task"]}, t, cond, con, tables, pilot=False,
                           gold_items=self.gold[hid]["items"], compact_last_n=self.man.get("compact_last_n"))
            ep.update(stratum=h["stratum"], kind=h["kind"], level=lv, attempt=attempt, seed=self.man["seed"],
                      manifest_sha256=self.man_sha, seq=seq, started_at=stamp(t0))
            self.state["episodes_since_check"] += 1
            infra = ep["n_steps"] >= 1 and all(s["status"] != "SUCCESS" for s in ep["steps"])
            line = {"ts": stamp(), "seq": seq, "trial": t, "hunt": hid, "level": lv, "cond": cond, "attempt": attempt,
                    "steps": ep["n_steps"], "wall_s": ep["episode_wall_s"], "void": ep["void"], "tool_events": ep["tool_events"],
                    "verdict": (ep["score"] or {}).get("verdict") if ep["score"] else (ep["final"] or {}).get("verdict"),
                    "recall": (ep["score"] or {}).get("recall") if ep["score"] else None,
                    "recall_strict": (ep["score"] or {}).get("recall_strict") if ep["score"] else None,
                    "over_trigger": (ep["score"] or {}).get("over_trigger") if ep["score"] else None,
                    "infra_failure": infra, "window_calls": self.window_calls()}
            if infra:
                write_json(os.path.join(self.out, f"INFRA_{base}__a{attempt}.json"), ep)
                self.consec_infra += 1
                with open(os.path.join(self.out, "run.log"), "a") as f:
                    f.write(json.dumps(line) + "\n")
                self.save()
                if self.consec_infra >= 2:
                    raise Exit(5, "two consecutive episodes with no successful agy call")
                return True
            self.consec_infra = 0
            if ep["void"]:
                ep["score"] = None  # excluded from scoring (ruling 1)
                write_json(os.path.join(self.out, f"VOID_{base}__a{attempt}.json"), ep)
                with open(os.path.join(self.out, "run.log"), "a") as f:
                    f.write(json.dumps(line) + "\n")
                if attempt == 1:
                    self.state["done"][k + "|a1void"] = {"status": "void_first", "steps": ep["n_steps"]}
                    self.save()
                    continue
                self.state["done"][k] = {"status": "void_final", "attempts": 2}
                self.save()
                return True
            write_json(os.path.join(self.out, base + ".json"), ep)
            with open(os.path.join(self.out, "run.log"), "a") as f:
                f.write(json.dumps(line) + "\n")
            self.state["done"][k] = {"status": "done", "attempts": attempt}
            self.save()
            return True
        return True

    def run(self):
        sched = self.schedule()
        total = len(sched)
        done = sum(1 for k, v in self.state["done"].items() if "|a1void" not in k)
        self.log(f"START manifest={os.path.basename(self.a.manifest)} sha={self.man_sha[:12]} episodes={total} done={done} "
                 f"seed={self.man['seed']} window={self.a.window_calls}/{self.a.window_seconds}s env={self.env.name}")
        cur_trial, ran = None, 0
        try:
            self.full_check("process start = window start")
            for seq, (t, c) in enumerate(sched, 1):
                if self.a.max_episodes and ran >= self.a.max_episodes:
                    raise Exit(0, f"--max-episodes {self.a.max_episodes} reached")
                if self.a.call_budget and len(self.state["calls"]) and self.calls_this_run >= self.a.call_budget:
                    raise Exit(0, "--call-budget reached")
                ran += int(self.run_cell(t, c, seq))
                if cur_trial != t:
                    cur_trial = t
        except Exit as e:
            self.state["stops"].append({"ts": stamp(), "code": e.code, "reason": e.reason})
            self.save()
            self.log(f"STOP code={e.code} reason={e.reason}")
            return e.code
        finished = sum(1 for k, v in self.state["done"].items() if "|a1void" not in k)
        self.state["stops"].append({"ts": stamp(), "code": 0, "reason": "complete", "finished": finished})
        self.save()
        self.log(f"COMPLETE {finished}/{total} episodes (void_final: "
                 f"{sum(1 for v in self.state['done'].values() if v['status'] == 'void_final')})")
        return 0

    calls_this_run = 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=os.path.join(FC, "run_manifest.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "r3_run"))
    ap.add_argument("--window-calls", type=int, default=800)
    ap.add_argument("--window-seconds", type=int, default=5 * 3600)
    ap.add_argument("--quota-floor", type=float, default=0.20)
    ap.add_argument("--max-episodes", type=int, default=0, help="stop cleanly after N episodes this run (0 = no limit)")
    ap.add_argument("--call-budget", type=int, default=0, help="stop cleanly after N agy calls this run (0 = no limit)")
    ap.add_argument("--order-only", action="store_true", help="print the schedule and exit")
    ap.add_argument("--backend", choices=["agy", "ollama"], default="agy", help="real backend (default: agy)")
    ap.add_argument("--stub", action="store_true", help="dry run: no agy calls")
    ap.add_argument("--stub-dir", default="")
    ap.add_argument("--stub-sleep", type=float, default=0.0)
    ap.add_argument("--stub-void", default="", help="comma list of hunt|level|cond|trial keys that void on attempt 1")
    ap.add_argument("--stub-void-final", default="", help="keys that void on both attempts")
    ap.add_argument("--stub-infra", default="", help="keys whose agy calls all fail")
    a = ap.parse_args()
    split = lambda s: [x for x in s.split(",") if x]  # noqa: E731
    if a.stub:
        env = StubEnv(a.stub_dir or os.path.join(a.out, "_stub"), a.stub_sleep, split(a.stub_void), split(a.stub_void_final), split(a.stub_infra))
    elif a.backend == "ollama":
        env = OllamaEnv(json.load(open(a.manifest)))
    else:
        env = RealEnv()
    if not a.stub and a.backend == "agy" and (a.window_calls != 800 or a.window_seconds != 5 * 3600 or a.quota_floor != 0.20):
        print("refusing: pacing and quota floor overrides are for --stub only", file=sys.stderr)
        return 6
    try:
        d = Driver(a, env)
    except Exit as e:
        print(f"setup error: {e.reason}", file=sys.stderr)
        return e.code
    if a.order_only:
        for i, (t, c) in enumerate(d.schedule(), 1):
            print(i, t, c["hunt"], f"{c['level']}x", c["condition"])
        return 0

    # count every agy call as it happens (also when an episode crashes half-way)
    real = env.call()

    def counted(model, prompt, schema, timeout=300):
        d.state["calls"].append(now())
        d.calls_this_run += 1
        return real(model, prompt, schema)
    H.BACKENDS[env.name] = counted
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda s, f: STOP.update(flag=signal.Signals(s).name))
    try:
        return d.run()
    except Exception as e:  # noqa: BLE001
        d.save()
        d.log(f"CRASH {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
