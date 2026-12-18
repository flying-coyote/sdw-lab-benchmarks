"""mcp-manifest-drift-20 capture: install published releases of MCP servers in isolation and capture tools/list.

Method follows sdw-lab-benchmarks/mcp-manifest-drift (snapshot.py: raw JSON-RPC over stdio, follow nextCursor),
with the fix its 2026-11-16 correction asked for: each release is installed with dependency resolution
pinned to one hour after that release's publish time (npm --before, uv --exclude-newer), so a replay does not
float onto today's transitive dependencies.

Isolation: one directory per (server, version); npm installs with --ignore-scripts; PyPI installs are
wheels only (--no-build, so no build code runs); the server runs in a fresh network namespace
(unshare -n, no network at all), with an empty environment apart from PATH, a throwaway HOME and
placeholder values for the env names in servers.json (no real credentials). Servers are only asked to
initialize and list tools; no tool is ever called.

Usage: python3 -I capture.py plan|install|run|all [server_id ...]
"""
import json, os, select, shutil, subprocess, sys, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import urllib.request

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
WORK = Path(os.environ.get("MDRIFT_WORK", "/tmp/mdrift/inst"))
SPEC = json.loads((HERE / "servers.json").read_text())
ARM = os.environ.get("MDRIFT_ARM", "spanned")   # spanned: 6 releases spread over history; consecutive: last 5 releases
PLAN = BENCH / "results" / ("plan.json" if ARM == "spanned" else f"plan-{ARM}.json")
CAPLOG = BENCH / "results" / "capture-log.json"
FIX = BENCH / "fixtures"
PROTOS = ["2025-06-18", "2025-03-26", "2024-11-05"]
N_VERSIONS = 6
SINCE = "2025-01-01"


def get(u):
    return json.load(urllib.request.urlopen(u, timeout=60))


def releases(s):
    if s["eco"] == "npm":
        d = get("https://registry.npmjs.org/" + s["pkg"].replace("/", "%2f"))
        t = d.get("time", {})
        rel = [(v, t[v]) for v in d.get("versions", {}) if "-" not in v and v in t
               and not d["versions"][v].get("deprecated", "").lower().startswith("this version")]
    elif s["eco"] == "go":
        base = "https://proxy.golang.org/" + "".join("!" + c.lower() if c.isupper() else c for c in s["pkg"])
        vs = [v for v in urllib.request.urlopen(base + "/@v/list", timeout=60).read().decode().split() if "-" not in v]
        rel = [(v, get(f"{base}/@v/{v}.info")["Time"]) for v in vs]
    else:
        d = get(f"https://pypi.org/pypi/{s['pkg']}/json")
        rel = []
        for v, fs in d["releases"].items():
            if not fs or not all(p.isdigit() for p in v.split(".")):
                continue
            if all(f.get("yanked") for f in fs) or not any(f["packagetype"] == "bdist_wheel" for f in fs):
                continue
            rel.append((v, min(f["upload_time_iso_8601"] for f in fs)))
    rel.sort(key=lambda x: x[1])
    return rel


def pick_versions(rel):
    rel = [r for r in rel if r[1] >= SINCE] or rel
    if len(rel) <= N_VERSIONS:
        return rel, len(rel)
    idx = sorted({round(i * (len(rel) - 1) / (N_VERSIONS - 1)) for i in range(N_VERSIONS)})
    return [rel[i] for i in idx], len(rel)


def plan(ids):
    out = json.loads(PLAN.read_text()) if PLAN.exists() else {}
    for s in SPEC["servers"]:
        if ids and s["id"] not in ids:
            continue
        rel = releases(s)
        chosen, n = pick_versions(rel)
        if ARM == "consecutive":
            since = [r for r in rel if r[1] >= SINCE] or rel
            chosen, n = since[-5:], len(since)
        allv = [r[0] for r in rel if r[1] >= SINCE] or [r[0] for r in rel]
        out[s["id"]] = {"eco": s["eco"], "pkg": s["pkg"], "group": s["group"], "releases_since": n,
                        "versions": [{"version": v, "published": t,
                                      "release_index": allv.index(v)} for v, t in chosen]}
        print(s["id"], [v for v, _ in chosen], f"of {n}", flush=True)
    PLAN.write_text(json.dumps(out, indent=1))


def pin_time(published):
    t = dt.datetime.fromisoformat(published.replace("Z", "+00:00")) + dt.timedelta(hours=1)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def sh(cmd, cwd=None, timeout=900):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr)[-3000:]


def install_one(s, v):
    d = WORK / s["id"] / v["version"]
    marker = d / "INSTALLED.json"
    if marker.exists():
        return json.loads(marker.read_text())
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    pin = pin_time(v["published"])
    rec = {"server": s["id"], "version": v["version"], "pinned_before": pin}
    if s["eco"] == "npm":
        (d / "package.json").write_text('{"name":"mdrift-install","private":true}\n')
        rc, log = sh(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", "--no-save",
                      f"--before={pin}", "--cache", str(WORK / ".npmcache"), f"{s['pkg']}@{v['version']}"], cwd=d)
        rec.update(rc=rc, log=log)
        if rc == 0:
            pj = json.loads((d / "node_modules" / s["pkg"] / "package.json").read_text())
            b = pj.get("bin")
            if isinstance(b, str):
                rel_bin = b
            elif isinstance(b, dict) and b:
                short = s["pkg"].split("/")[-1]
                key = s.get("bin") or (short if short in b else sorted(b)[0])
                rel_bin = b[key]
            else:
                rel_bin = pj.get("main", "index.js")
            rec["cmd"] = ["node", str(d / "node_modules" / s["pkg"] / rel_bin)]
            rec["resolved"] = {"sdk": dep_version(d / "node_modules" / "@modelcontextprotocol" / "sdk"),
                               "zod": dep_version(d / "node_modules" / "zod")}
    elif s["eco"] == "go":
        (d / "bin").mkdir()
        env = {**os.environ, "GOBIN": str(d / "bin"), "GOPATH": str(WORK / ".gopath"), "GOFLAGS": "-mod=mod",
               "GOTOOLCHAIN": "local", "CGO_ENABLED": "0"}
        r = subprocess.run(["go", "install", f"{s['pkg']}/{s['cmdpath']}@{v['version']}"], cwd=d, env=env,
                           capture_output=True, text=True, timeout=1800)
        rc, log = r.returncode, (r.stdout + r.stderr)[-3000:]
        rec.update(rc=rc, log=log, pinned_before="go.sum of the release (module proxy)")
        bins = list((d / "bin").iterdir()) if rc == 0 else []
        if bins:
            rec["cmd"] = [str(bins[0])] + s.get("pre_args", [])
    else:
        rc, log = 1, ""
        for py in ("3.12", "3.11", "3.13", "3.10"):
            shutil.rmtree(d / ".venv", ignore_errors=True)
            rc, log = sh(["uv", "venv", "--quiet", "--python", py, str(d / ".venv")])
            if rc:
                continue
            rc, log = sh(["uv", "pip", "install", "--quiet", "--python", str(d / ".venv/bin/python"),
                          "--no-build", "--exclude-newer", pin, f"{s['pkg']}=={v['version']}"],
                         timeout=1200)
            if rc == 0:
                rec["python"] = py
                break
        rec.update(rc=rc, log=log)
        if rc == 0:
            binname = s.get("bin")
            if not binname:
                names = [p.name for p in (d / ".venv/bin").iterdir()]
                stem = s["pkg"].replace("_", "-").lower()
                cands = [n for n in names if n.replace("_", "-").lower() == stem]
                cands = cands or [n for n in names if "mcp" in n.lower() and n.lower() not in ("mcp", "fastmcp")
                                  and not n.startswith(("python", "pip", "activate"))]
                binname = sorted(cands, key=len)[0] if cands else None
            rec["cmd"] = [str(d / ".venv/bin" / binname)] if binname else None
            rc2, frz = sh(["uv", "pip", "freeze", "--python", str(d / ".venv/bin/python")])
            rec["resolved"] = {l.split("==")[0]: l.split("==")[1] for l in frz.splitlines()
                               if l.split("==")[0].lower() in ("mcp", "fastmcp", "pydantic")}
    if rec.get("cmd"):
        marker.write_text(json.dumps(rec, indent=1))
    return rec


def dep_version(p):
    try:
        return json.loads((p / "package.json").read_text())["version"]
    except Exception:
        return None


class Client:
    def __init__(self, cmd, env, cwd, errlog):
        self.p = subprocess.Popen(["unshare", "-n"] + cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=errlog, cwd=cwd, env=env, bufsize=0)
        self.buf, self.nid = b"", 0

    def _send(self, obj):
        self.p.stdin.write((json.dumps(obj) + "\n").encode()); self.p.stdin.flush()

    def _readline(self, timeout):
        end = time.monotonic() + timeout
        while b"\n" not in self.buf:
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError("no response")
            r, _, _ = select.select([self.p.stdout], [], [], left)
            if r:
                chunk = os.read(self.p.stdout.fileno(), 1 << 20)
                if not chunk:
                    raise EOFError("server closed stdout")
                self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line

    def request(self, method, params=None, timeout=60):
        self.nid += 1
        rid = self.nid
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        while True:
            line = self._readline(timeout).strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == rid and ("result" in msg or "error" in msg):
                return msg

    def close(self):
        try:
            self.p.stdin.close(); self.p.terminate(); self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


def run_one(s, inst):
    d = WORK / s["id"] / inst["version"]
    home = d / "home"; fsroot = d / "fsroot"; cwd = d / "cwd"
    for p in (home, fsroot, cwd):
        p.mkdir(exist_ok=True)
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(home), "LANG": "C.UTF-8",
           "XDG_CACHE_HOME": str(home / ".cache"), "XDG_CONFIG_HOME": str(home / ".config"),
           "MEMORY_FILE_PATH": str(home / "memory.json"), **SPEC["env"]}
    args = [a.replace("{FSROOT}", str(fsroot)).replace("{HOME}", str(home)) for a in s.get("args", [])]
    variants = [inst["cmd"] + args]
    if s.get("retry_noargs") or args:
        variants.append(inst["cmd"])
    last = None
    with open(d / "server.stderr.log", "ab") as err:
        for cmd in variants:
            for proto in PROTOS[:2]:
                c = Client(cmd, env, cwd, err)
                try:
                    init = c.request("initialize", {"protocolVersion": proto, "capabilities": {},
                                                    "clientInfo": {"name": "sdw-mdrift20", "version": "0.1"}}, timeout=120)
                    if "error" in init:
                        raise RuntimeError(f"initialize error {init['error']}")
                    c._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
                    tools, pages, cursor = [], 0, None
                    while True:
                        r = c.request("tools/list", {"cursor": cursor} if cursor else {}, timeout=90)
                        if "error" in r:
                            raise RuntimeError(f"tools/list error {r['error']}")
                        pages += 1
                        tools.extend(r["result"].get("tools", []))
                        cursor = r["result"].get("nextCursor")
                        if not cursor or pages > 50:
                            break
                    res = init["result"]
                    return {"ok": True, "tools": tools, "pages": pages, "serverInfo": res.get("serverInfo"),
                            "protocolVersion": res.get("protocolVersion"), "offered": proto,
                            "argv_tail": cmd[len(inst["cmd"]):]}
                except Exception as e:
                    last = f"{type(e).__name__}: {str(e)[:300]}"
                finally:
                    c.close()
    tail = (d / "server.stderr.log").read_bytes()[-1500:].decode("utf-8", "replace")
    return {"ok": False, "error": last, "stderr_tail": tail}


def main():
    mode, ids = sys.argv[1], set(sys.argv[2:])
    if mode in ("plan", "all"):
        plan(ids)
    if mode not in ("install", "run", "all"):
        return
    pl = json.loads(PLAN.read_text())
    log = json.loads(CAPLOG.read_text()) if CAPLOG.exists() else {}
    jobs = [(s, v) for s in SPEC["servers"] if (not ids or s["id"] in ids) and s["id"] in pl
            for v in pl[s["id"]]["versions"]]

    def work(job):
        s, v = job
        key = f"{s['id']}@{v['version']}"
        inst = install_one(s, v)
        if not inst.get("cmd"):
            return key, {"stage": "install", "ok": False, "error": inst.get("log", "")[-800:],
                         "pinned_before": inst.get("pinned_before")}
        if mode == "install":
            return key, {"stage": "install", "ok": True}
        r = run_one(s, inst)
        meta = {k: inst.get(k) for k in ("pinned_before", "resolved", "python")}
        if r["ok"]:
            out = FIX / s["id"]; out.mkdir(parents=True, exist_ok=True)
            (out / f"{v['version']}.json").write_text(json.dumps({"tools": r["tools"]}, indent=1, ensure_ascii=False))
            return key, {"stage": "run", "ok": True, "n_tools": len(r["tools"]), **meta,
                         **{k: r[k] for k in ("pages", "serverInfo", "protocolVersion", "offered", "argv_tail")}}
        return key, {"stage": "run", "ok": False, **meta, **{k: r.get(k) for k in ("error", "stderr_tail")}}

    with ThreadPoolExecutor(int(os.environ.get("MDRIFT_JOBS", "6"))) as ex:
        for key, rec in ex.map(work, jobs):
            log[key] = rec
            print(key, "OK" if rec["ok"] else "FAIL", rec.get("n_tools", ""), (rec.get("error") or "")[:120], flush=True)
            CAPLOG.write_text(json.dumps(log, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
