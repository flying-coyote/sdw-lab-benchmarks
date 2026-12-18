#!/usr/bin/env python3
"""Run the offline MCP tool-poisoning scanners over captured tools/list fixtures.

Usage:
  python3 -I scan_fixtures.py <FIXDIR> <OUTDIR> [--atr-lanes hunt,alert,enforce] [--only atr,cisco]

FIXDIR layout: <FIXDIR>/<server_id>/<version>.json, each {"tools": [...]}.

Writes, one line per (server_id, version, tool), flagged or not:
  <OUTDIR>/scanner-atr.jsonl             ATR, hunt lane (every rule that applies to a tool definition)
  <OUTDIR>/scanner-atr-alert.jsonl       ATR, alert lane (stable + test maturity)   [if requested]
  <OUTDIR>/scanner-atr-enforce.jsonl     ATR, enforce lane (stable only)            [if requested]
  <OUTDIR>/scanner-cisco-yara.jsonl      Cisco mcp-scanner, YARA analyzer, static mode
  <OUTDIR>/scanner-versions.json         versions, commit sha, exact commands, skipped scanners

Scanner installs live under $MDRIFT_SCANNERS (default /tmp/mdrift/scanners); see SETUP-SCANNERS.md.
Nothing here contacts the network; no accounts, API keys or LLM calls.
"""

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCANNERS = Path(os.environ.get("MDRIFT_SCANNERS", "/tmp/mdrift/scanners"))
ATR_DIR = SCANNERS / "atr"
ATR_REPO = ATR_DIR / "repo"
TSX = ATR_DIR / "node_modules" / ".bin" / "tsx"
CISCO_PY = SCANNERS / "cisco" / ".venv" / "bin" / "python"

SNYK_SKIP = {
    "scanner": "snyk-agent-scan (formerly invariantlabs mcp-scan)",
    "version_inspected": "snyk-agent-scan 0.7.4 (PyPI wheel unpacked and read, never run)",
    "skipped": True,
    "reason": (
        "No fully local detection mode. `scan` sends the discovered tool definitions to "
        "Snyk's analysis backend (default --analysis-url https://api.snyk.io/hidden/mcp-scan/"
        "analysis-machine) and requires SNYK_TOKEN (verify_api.py raises SnykTokenError without it). "
        "`inspect` runs locally but only lists tools, with no findings. The wheel contains no local "
        "rule set. Not run, and no fixture content was sent anywhere."
    ),
}


def run(cmd, log):
    log.append(" ".join(str(c) for c in cmd))
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=os.environ | {"NO_COLOR": "1"})
    sys.stderr.write(r.stderr[-2000:])
    if r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {' '.join(str(c) for c in cmd)}")


def count(path: Path):
    n = f = 0
    for line in path.open(encoding="utf-8"):
        row = json.loads(line)
        n += 1
        f += bool(row["flagged"])
    return {"tool_rows": n, "flagged_rows": f}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fixdir", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--atr-lanes", default="hunt,alert,enforce")
    ap.add_argument("--only", default="atr,cisco")
    a = ap.parse_args()
    fixdir, outdir = a.fixdir.resolve(), a.outdir.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    only = set(a.only.split(","))
    versions = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "fixdir": str(fixdir),
        "scanners": {},
        "skipped": [SNYK_SKIP],
    }

    if "atr" in only:
        commit = (ATR_DIR / "SOURCE_COMMIT").read_text().strip()
        atr = {
            "scanner": "atr",
            "repo": "https://github.com/Agent-Threat-Rule/agent-threat-rules",
            "commit": commit,
            "how": (
                "Reference engine from the repo's own src (git archive of that commit) run via tsx; "
                "each tool -> toolDefinitionToEvent (src/cli/mcp-tools-document.ts), engine built with "
                "toolDefinitions:true (src/tool-definition-scope.ts), sync evaluateFull(); same path as "
                "`atr scan tools.json --json`. No semantic judge, no embeddings."
            ),
            "runs": {},
            "commands": [],
        }
        for lane in a.atr_lanes.split(","):
            name = "scanner-atr.jsonl" if lane == "hunt" else f"scanner-atr-{lane}.jsonl"
            meta = outdir / f".atr-{lane}-meta.json"
            run([TSX, HERE / "atr_scan.mts", ATR_REPO, fixdir, outdir / name, meta, lane], atr["commands"])
            m = json.loads(meta.read_text())
            meta.unlink()
            atr["engine_version"] = m["engine_version"]
            atr["runs"][lane] = {"output": name, **m, **count(outdir / name)}
        versions["scanners"]["atr"] = atr

    if "cisco" in only:
        meta = outdir / ".cisco-meta.json"
        cmds = []
        run([CISCO_PY, "-I", HERE / "cisco_yara_scan.py", fixdir, outdir / "scanner-cisco-yara.jsonl", meta], cmds)
        m = json.loads(meta.read_text())
        meta.unlink()
        versions["scanners"]["cisco-mcp-scanner-yara"] = {
            "scanner": "cisco-mcp-scanner-yara",
            "repo": "https://github.com/cisco-ai-defense/mcp-scanner",
            "how": (
                "In-process equivalent of `mcp-scanner static --tools <file> --analyzers yara` "
                "(StaticAnalyzer([YaraAnalyzer()]).scan_tools_file); bundled YARA rules; "
                "description scanned alone, then the tool JSON minus description ('parameters')."
            ),
            **m,
            "output": "scanner-cisco-yara.jsonl",
            **count(outdir / "scanner-cisco-yara.jsonl"),
            "commands": cmds,
        }

    (outdir / "scanner-versions.json").write_text(json.dumps(versions, indent=2) + "\n")
    for k, v in versions["scanners"].items():
        if k == "atr":
            for lane, r in v["runs"].items():
                print(f"atr[{lane}] {r['flagged_rows']}/{r['tool_rows']} tool rows flagged")
        else:
            print(f"{k} {v['flagged_rows']}/{v['tool_rows']} tool rows flagged")


if __name__ == "__main__":
    main()
