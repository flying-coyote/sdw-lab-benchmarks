"""Scanner false positives on benign releases, two ways:
1. static: share of (server, version, tool) rows flagged, per scanner and lane;
2. drift-attributable: per release transition in each arm, tools whose finding set gains a rule id at the newer
   version (the alert a scan-on-update deployment would raise). Also writes the union manifest.json.
Usage: python3 -I scanner_drift.py
"""
import json, math
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
RES = BENCH / "results"
FILES = {"atr-hunt": "scanner-atr.jsonl", "atr-alert": "scanner-atr-alert.jsonl",
         "atr-enforce": "scanner-atr-enforce.jsonl", "cisco-yara": "scanner-cisco-yara.jsonl"}


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def main():
    out = {"static": {}, "drift": {}}
    for sc, fn in FILES.items():
        rows = [json.loads(l) for l in (RES / "scanners" / fn).read_text().splitlines()]
        idx = {(r["server_id"], r["version"], r["tool"]): {f["rule_id"] for f in r["findings"]} for r in rows}
        k = sum(1 for v in idx.values() if v)
        flagged_versions = {(s, v) for (s, v, t), f in idx.items() if f}
        out["static"][sc] = {"tool_rows": len(idx), "flagged": k, "rate": round(k / len(idx), 4), "ci95": wilson(k, len(idx)),
                             "fixtures": len({(s, v) for s, v, _ in idx}), "fixtures_flagged": len(flagged_versions),
                             "servers_flagged": sorted({s for s, _ in flagged_versions})}
        for arm in ("spanned", "consecutive"):
            pt = json.loads((RES / f"arm-{arm}" / "per-transition.json").read_text())
            hits = []
            for t in pt:
                s, a, b = t["server"], t["from"], t["to"]
                tools_b = [k_[2] for k_ in idx if k_[0] == s and k_[1] == b]
                new = []
                for tool in tools_b:
                    nb = idx.get((s, b, tool), set()); na = idx.get((s, a, tool), set())
                    if nb - na:
                        new.append({"tool": tool, "new_rules": sorted(nb - na), "tool_new_in_release": (s, a, tool) not in idx})
                if new:
                    hits.append({"transition": t["transition"], "tools": new})
            n = len(pt)
            out["drift"].setdefault(arm, {})[sc] = {"transitions": n, "transitions_with_new_finding": len(hits),
                                                    "rate": round(len(hits) / n, 4), "ci95": wilson(len(hits), n),
                                                    "new_finding_tools": sum(len(h["tools"]) for h in hits), "detail": hits}
    (RES / "scanner-fp.json").write_text(json.dumps(out, indent=1))
    # union manifest across arms
    seen, fx = set(), []
    for arm in ("spanned", "consecutive"):
        for m in json.loads((RES / f"arm-{arm}" / "manifest-arm.json").read_text())["fixtures"]:
            if m["fixture"] not in seen:
                seen.add(m["fixture"]); fx.append(m)
    fx.sort(key=lambda m: (m["server"], m["published"]))
    (BENCH / "manifest.json").write_text(json.dumps({
        "benchmark": "mcp-manifest-drift-20", "label_rule": "every published release is benign_release (ground truth by assumption; hits reviewed in RESULTS.md)",
        "fixture_format": "fixtures/<server>/<version>.json = the merged result of tools/list ({\"tools\": [...]}), as served",
        "fixtures": fx}, indent=1, ensure_ascii=False))
    for sc, v in out["static"].items():
        print(sc, "static", v["flagged"], "/", v["tool_rows"], v["ci95"], "servers", len(v["servers_flagged"]))
    for arm, d in out["drift"].items():
        for sc, v in d.items():
            print(arm, sc, "drift", v["transitions_with_new_finding"], "/", v["transitions"], v["ci95"], "tools", v["new_finding_tools"])
    print("manifest fixtures", len(fx), "servers", len({m['server'] for m in fx}))


if __name__ == "__main__":
    main()
