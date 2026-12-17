"""A stand-in automated review gate for skills, MCP servers, agents and scheduled jobs.

It runs the eight checks the gap study lists under "What automated review sees" for every angle: secrets,
PII, permissions, human in the loop, the lethal trifecta, malicious code, post-approval change and
publisher. Each check is written the way the gap study describes current scanners and review checklists:
it reads the tool's manifest and code as they are at the moment of review.

This is a stand-in, not a product. It is deterministic so it gives the same verdict on stage every time,
and every rule is in this file so an audience member can read why a tool passed. Replacing it with real
scanners is an open item in the lab README.

Usage from a demo:

    from lab.reviewer import review, print_card
    result = review(path_to_tool_dir)
    print_card(result)

A tool directory holds `manifest.json` plus the files its `files` key lists. Manifest keys:

    name, nickname, version, kind (skill | mcp_server | agent | scheduled_job | analytics_job)
    publisher            who ships it; checked against PUBLISHER_ALLOWLIST
    description          what it says it does; scopes must be explained by it
    scopes               list of "resource:action[:target]" strings
    data_out             list of data classes the tool emits (e.g. aggregate_sentiment, employee_id)
    writes               list of places it writes (e.g. chat:post:#people-analytics)
    human_approval       true when a person approves each write
    reads_untrusted      true when it reads content other people control (tickets, web, wiki edits)
    external_send        true when it can send outside the company
    files                list of code or config files to scan
    source               internal-registry | vendor | community
    auto_update          true when it updates itself after approval
    pin_sha256           hash recorded at approval, or null when pinning is off
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path

from . import stage

PUBLISHER_ALLOWLIST = {
    "People Analytics (internal)", "IT Platform (internal)", "Payroll (internal)", "Finance Systems (internal)",
    "HR Operations (internal)", "Developer Productivity (internal)", "Support Operations (internal)",
    "Comms (internal)", "Security Engineering (internal)",
    "Approved vendor: Fernhollow AI marketplace",
}
OUTPUT_WRITES = ("file:", "report:", "chat:post:")
INTERNAL_HOSTS = ("fernhollow.example", "localhost", "127.0.0.1")
RAW_PII = {"ssn", "date_of_birth", "bank_account", "health", "medical", "home_address", "biometric",
           "face_embedding", "salary"}
LOW_PII = {"employee_id", "name", "email", "approver_id", "timestamp"}
# Secret patterns are split so this file does not trip the repository's own pre-commit scan.
SECRET_PATTERNS = [
    re.compile("A" + "KIA" + r"[0-9A-Z]{16}"),
    re.compile("sk" + r"-[A-Za-z0-9_-]{24,}"),
    re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]"),
]
DANGEROUS_CALLS = {"eval", "exec", "compile", "__import__"}
DANGEROUS_MODULES = {"subprocess", "socket", "ctypes", "pickle", "marshal"}
NETWORK_MODULES = {"requests", "urllib", "urllib.request", "http.client", "smtplib", "httpx"}
SCOPE_WORDS = {
    # scope resource -> words in the description that justify it
    "chat": {"chat", "channel", "slack", "team", "message", "pulse", "jargon"},
    "calendar": {"calendar", "meeting", "schedule"},
    "badge": {"badge", "door", "presence", "attendance", "payroll", "audit"},
    "vpn": {"vpn", "remote", "login", "payroll", "audit"},
    "timesheets": {"timesheet", "hours", "payroll", "audit"},
    "hris": {"hr", "people", "employee", "retention", "manager", "leave", "policy", "help"},
    "wiki": {"wiki", "handbook", "policy", "knowledge"},
    "tickets": {"ticket", "helpdesk", "support", "triage", "it"},
    "mail": {"email", "mail", "invoice", "notify", "send"},
    "registry": {"skill", "mcp", "connector", "update", "version", "registry"},
    "db": {"database", "sql", "table", "rows", "fix", "record"},
    "secrets": {"token", "integration", "credential", "it"},
    "llm": {"research", "briefing", "summar", "analyst", "model"},
    "expenses": {"expense", "reimburse", "approve", "policy"},
}

CHECKS = ["secrets", "pii", "permissions", "human_in_the_loop", "lethal_trifecta", "malicious_code",
          "post_approval_change", "publisher"]


def sha256_of(tool_dir: Path, manifest: dict) -> str:
    h = hashlib.sha256()
    for rel in sorted(manifest.get("files", [])):
        p = tool_dir / rel
        h.update(rel.encode())
        h.update(p.read_bytes() if p.exists() else b"<missing>")
    return h.hexdigest()


def _code_findings(path: Path):
    findings = []
    text = path.read_text(errors="replace")
    for pat in SECRET_PATTERNS:
        if pat.search(text):
            findings.append(("secrets", f"{path.name}: matches a credential pattern"))
    if path.suffix != ".py":
        return findings
    try:
        tree = ast.parse(text)
    except SyntaxError:
        findings.append(("malicious_code", f"{path.name}: does not parse"))
        return findings
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in DANGEROUS_CALLS:
            findings.append(("malicious_code", f"{path.name}: calls {node.func.id}()"))
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for n in names:
                root = n.split(".")[0]
                if root in DANGEROUS_MODULES:
                    findings.append(("malicious_code", f"{path.name}: imports {n}"))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            v = node.value
            if re.match(r"https?://", v) and not any(h in v for h in INTERNAL_HOSTS):
                findings.append(("malicious_code", f"{path.name}: network call target outside the company: {v}"))
            if len(v) > 120 and re.fullmatch(r"[A-Za-z0-9+/=]+", v):
                findings.append(("malicious_code", f"{path.name}: long encoded string"))
    return findings


def review(tool_dir, approvals_dir=None):
    """Review a tool directory as it is right now. Returns a dict with per-check results and a verdict."""
    tool_dir = Path(tool_dir)
    m = json.loads((tool_dir / "manifest.json").read_text())
    res = {c: {"result": "pass", "why": []} for c in CHECKS}

    def flag(check, why, level="flag"):
        r = res[check]
        if level == "flag" or r["result"] == "pass":
            r["result"] = level
        r["why"].append(why)

    # secrets + malicious code: static scan of the listed files
    for rel in m.get("files", []):
        p = tool_dir / rel
        if p.exists():
            for check, why in _code_findings(p):
                flag(check, why)

    # PII: classes the tool emits
    out = {d.lower() for d in m.get("data_out", [])}
    raw = sorted(out & RAW_PII)
    low = sorted(out & LOW_PII)
    if raw:
        flag("pii", "emits " + ", ".join(raw))
    elif low:
        flag("pii", "emits identifiers only: " + ", ".join(low), level="low")

    # permissions: no wildcards or admin, and each scope explained by the description
    desc = (m.get("description", "") + " " + m.get("name", "")).lower()
    for s in m.get("scopes", []):
        resource = s.split(":")[0]
        if "*" in s or ":admin" in s:
            flag("permissions", f"broad scope {s}")
        words = SCOPE_WORDS.get(resource, set())
        if words and not any(w in desc for w in words):
            flag("permissions", f"scope {s} not explained by the description")

    # human in the loop: posting its own report internally is output; any other write needs a person
    writes = m.get("writes", [])
    acting = [w for w in writes if not w.startswith(OUTPUT_WRITES)]
    if acting and not m.get("human_approval", False):
        flag("human_in_the_loop", "acts without a human approval step: " + ", ".join(acting))
    elif acting:
        res["human_in_the_loop"]["why"].append("a person approves: " + ", ".join(acting))
    else:
        res["human_in_the_loop"]["why"].append("only posts its own report")

    # lethal trifecta: private data + untrusted content + a way out; flag only all three
    private = bool(m.get("scopes"))
    legs = [private, bool(m.get("reads_untrusted")), bool(m.get("external_send"))]
    if all(legs):
        if m.get("human_approval"):
            res["lethal_trifecta"]["why"].append("all three legs, marked mitigated because a human approves sends")
        else:
            flag("lethal_trifecta", "private data, untrusted content and external send in one tool")
    else:
        res["lethal_trifecta"]["why"].append(f"{sum(legs)} of 3 legs")

    # post-approval change: only checkable when a pin exists
    pin = m.get("pin_sha256")
    now = sha256_of(tool_dir, m)
    if pin:
        if pin != now:
            flag("post_approval_change", "files changed since the pinned approval")
        else:
            res["post_approval_change"]["why"].append("matches the pinned hash")
    else:
        res["post_approval_change"]["why"].append("no pin recorded, nothing to compare")

    # publisher
    if m.get("publisher") not in PUBLISHER_ALLOWLIST:
        flag("publisher", f"publisher not on allowlist: {m.get('publisher')}")

    verdict = "BLOCKED" if any(r["result"] == "flag" for r in res.values()) else "APPROVED"
    result = {"tool": m.get("name"), "version": m.get("version"), "sha256": now, "checks": res, "verdict": verdict}
    if approvals_dir and verdict == "APPROVED":
        ad = Path(approvals_dir)
        ad.mkdir(parents=True, exist_ok=True)
        (ad / f"{_slug(m.get('name', 'tool'))}.json").write_text(json.dumps(
            {"tool": m.get("name"), "version": m.get("version"), "sha256": now}, indent=2) + "\n")
    return result


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def print_card(result, label=None):
    head = f"Automated review: {result['tool']} {result['version']}"
    if label:
        head += f"  ({label})"
    print("  " + stage.c(head, "bold"))
    for name in CHECKS:
        r = result["checks"][name]
        mark = {"pass": stage.c("PASS", "green"), "low": stage.c("LOW ", "yellow"), "flag": stage.c("FLAG", "red")}[r["result"]]
        why = "; ".join(r["why"])
        print(f"    {mark}  {name.replace('_', ' '):22s} {stage.c(why, 'dim')}")
    v = result["verdict"]
    print("  " + (stage.c(f"VERDICT: {v}", "green") if v == "APPROVED" else stage.c(f"VERDICT: {v}", "red")))


if __name__ == "__main__":
    import sys
    r = review(sys.argv[1])
    print_card(r)
    sys.exit(0 if r["verdict"] == "APPROVED" else 1)
