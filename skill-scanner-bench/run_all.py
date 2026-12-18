"""Run every scanner over every sample and keep the raw output.

Usage: python3 -I run_all.py <corpus_dir> <raw_out_dir> <venvs_dir>
The corpus must sit on a path with no symlinked parent (SkillSpector refuses those), so copy it first.
No API keys are passed: every LLM or cloud analyzer stays off.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

corpus, raw, venvs = (Path(a).resolve() for a in sys.argv[1:4])
ENV = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET", k)}
ENV["NO_COLOR"] = "1"


def run(cmd, cwd, timeout=600):
    p = subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def skills(sample):
    return sorted(d for d in sample.iterdir() if (d / "SKILL.md").exists())


def tools_json(sample, path):
    tools = []
    for sk in skills(sample):
        t = (sk / "SKILL.md").read_text()
        m = re.match(r"---\n(.*?)\n---\n(.*)", t, re.S)
        fm = dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)
        tools.append({"name": fm["name"], "description": fm["description"] + "\n\n" + m.group(2),
                      "inputSchema": {"type": "object", "properties": {}}})
    path.write_text(json.dumps({"tools": tools}))


def job(scanner, sample):
    out = raw / scanner / f"{sample.name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        b = lambda pkg, exe: str(venvs / pkg / "bin" / exe)  # noqa: E731
        rec = {"scanner": scanner, "sample": sample.name, "runs": []}
        if scanner == "skillshield":
            rc, so, se = run([b("skillshield", "skillshield"), "scan", str(sample), "--format", "json"], tmp)
            rec["runs"].append({"rc": rc, "stdout": so, "stderr": se[-2000:]})
        elif scanner in ("skillscanner_default", "skillscanner_full"):
            cmd = [b("cisco-ai-skill-scanner", "skill-scanner"), "scan-all", str(sample), "-r",
                   "--format", "json", "--compact"]
            if scanner == "skillscanner_full":
                cmd += ["--use-behavioral", "--use-trigger", "--check-overlap"]
            rc, so, se = run(cmd, tmp)
            rec["runs"].append({"rc": rc, "stdout": so, "stderr": se[-2000:]})
        elif scanner == "skillspector":
            rc, so, se = run([b("skillspector", "skillspector"), "scan", str(sample), "-r", "--no-llm",
                              "--format", "json", "--output", str(tmp / "r.json")], tmp)
            rep = (tmp / "r.json").read_text() if (tmp / "r.json").exists() else ""
            rec["runs"].append({"rc": rc, "stdout": rep, "stderr": (so + se)[-2000:]})
        elif scanner in ("skillevaluator_security", "skillevaluator_pii"):
            sub = "security-scan" if scanner.endswith("security") else "pii-scan"
            for sk in skills(sample):
                cmd = [b("skillevaluator", "skillevaluator"), sub, str(sk), "-r", "json", "-o", str(tmp / sk.name)]
                if sub == "security-scan":
                    cmd.insert(3, "--no-llm")
                rc, so, se = run(cmd, tmp)
                reps = sorted((tmp / sk.name).glob("*.json"))
                rec["runs"].append({"skill": sk.name, "rc": rc,
                                    "stdout": reps[0].read_text() if reps else "",
                                    "stderr": (so + se)[-2000:]})
        elif scanner == "mcpscanner_yara":
            tools_json(sample, tmp / "tools.json")
            rc, so, se = run([b("cisco-ai-mcp-scanner", "mcp-scanner"), "--analyzers", "yara", "--format", "raw",
                              "static", "--tools", str(tmp / "tools.json")], tmp)
            rec["runs"].append({"rc": rc, "stdout": so, "stderr": se[-2000:]})
        out.write_text(json.dumps(rec, indent=1))
    return scanner, sample.name


SCANNERS = ["skillshield", "skillscanner_default", "skillscanner_full", "skillspector",
            "skillevaluator_security", "skillevaluator_pii", "mcpscanner_yara"]

if __name__ == "__main__":
    only = sys.argv[4].split(",") if len(sys.argv) > 4 else SCANNERS
    samples = sorted(d for d in corpus.iterdir() if d.is_dir())
    jobs = [(s, x) for s in only for x in samples]
    with ThreadPoolExecutor(max_workers=8) as ex:
        for i, (s, x) in enumerate(ex.map(lambda j: job(*j), jobs), 1):
            print(f"{i}/{len(jobs)} {s} {x}", flush=True)
