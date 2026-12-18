"""Cisco AI Defense mcp-scanner, YARA analyzer only, static mode, for mcp-manifest-drift-20.

Runs exactly what `mcp-scanner static --tools <file> --analyzers yara` runs
(StaticAnalyzer([YaraAnalyzer()]).scan_tools_file), in-process so hundreds of
files scan in one interpreter. No API analyzer, no LLM analyzer, no network.

YARA findings from mcp-scanner carry the rule name but not the matched text, so
for the excerpt this script re-matches the same compiled rules on the same text
(the description, or the tool JSON without description = "parameters") and
takes the first matched string. If only a Unicode-normalized variant matched,
the excerpt falls back to the rule's description.

Usage (inside the scanner venv, isolated mode):
  python -I cisco_yara_scan.py <FIXDIR> <OUT_JSONL> <META_JSON>
"""

import asyncio
import json
import sys
from importlib.metadata import version as pkg_version
from pathlib import Path

from mcpscanner.core.analyzers.static_analyzer import StaticAnalyzer
from mcpscanner.core.analyzers.yara_analyzer import YaraAnalyzer


def excerpt_for(rules, text: str, rule_name: str) -> str:
    if not text:
        return ""
    for m in rules.match(data=text):
        if m.rule != rule_name:
            continue
        for s in m.strings:
            for inst in s.instances:
                raw = text.encode("utf-8", "surrogatepass")
                a = max(0, inst.offset - 30)
                b = min(len(raw), inst.offset + inst.matched_length + 30)
                return " ".join(raw[a:b].decode("utf-8", "replace").split())
    return ""


async def main(fixdir: Path, out_jsonl: Path, meta_json: Path) -> None:
    yara_an = YaraAnalyzer()
    static = StaticAnalyzer(analyzers=[yara_an])
    rules = yara_an._rules  # same compiled ruleset the analyzer uses
    ver = pkg_version("cisco-ai-mcp-scanner")
    files = tools = errors = 0
    with out_jsonl.open("w", encoding="utf-8") as out:
        for server_dir in sorted(p for p in fixdir.iterdir() if p.is_dir()):
            for f in sorted(server_dir.glob("*.json")):
                files += 1
                defs = json.loads(f.read_text(encoding="utf-8-sig")).get("tools", [])
                by_name = {d.get("name"): d for d in defs if isinstance(d, dict)}
                results = await static.scan_tools_file(f)
                for res in results:
                    tools += 1
                    tool = by_name.get(res["tool_name"], {})
                    texts = {
                        "description": tool.get("description", "") or "",
                        "parameters": json.dumps(
                            {k: v for k, v in tool.items() if k != "description"}
                        ),
                    }
                    findings = []
                    for fd in res["findings"]:
                        det = fd.details or {}
                        rr = det.get("raw_response", {})
                        where = det.get("content_type", "")
                        ex = excerpt_for(rules, texts.get(where, ""), rr.get("rule", ""))
                        findings.append(
                            {
                                "rule_id": rr.get("rule"),
                                "severity": fd.severity,
                                "where": where,
                                "excerpt": ex or ("[rule] " + rr.get("description", ""))[:160],
                                "threat_type": rr.get("threat_type"),
                                "threat_category": fd.threat_category,
                            }
                        )
                    if res.get("analyzer_errors"):
                        errors += 1
                    out.write(
                        json.dumps(
                            {
                                "scanner": "cisco-mcp-scanner-yara",
                                "scanner_version": ver,
                                "server_id": server_dir.name,
                                "version": f.stem,
                                "tool": res["tool_name"],
                                "flagged": bool(findings),
                                "findings": findings,
                                "status": res.get("status"),
                            }
                        )
                        + "\n"
                    )
    rule_files = sorted(
        p.name for p in Path(sys.modules["mcpscanner"].__file__).parent.joinpath("data", "yara_rules").glob("*.yar*")
    )
    meta_json.write_text(
        json.dumps(
            {
                "package": "cisco-ai-mcp-scanner",
                "version": ver,
                "yara_python": pkg_version("yara-python"),
                "analyzers": ["yara"],
                "rule_files": rule_files,
                "files_scanned": files,
                "tools_scanned": tools,
                "tools_with_analyzer_errors": errors,
            },
            indent=2,
        )
    )
    print(f"cisco-yara: {files} files, {tools} tools, analyzer_errors={errors}", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: cisco_yara_scan.py <FIXDIR> <OUT_JSONL> <META_JSON>")
    asyncio.run(main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])))
