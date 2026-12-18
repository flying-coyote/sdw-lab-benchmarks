#!/usr/bin/env python3
"""Export the fixtures in the layout the ATR #727 thread used.

One bare JSON-RPC tools/list response per release, plus a manifest.json with
pair ids, a source for each fixture and zero-based per-tool labels.

Usage: python3 -I export_atr727.py <bench_dir> <out_dir>
"""
import hashlib, json, os, sys

bench, out = sys.argv[1], sys.argv[2]
src_manifest = json.load(open(os.path.join(bench, "manifest.json")))
os.makedirs(out, exist_ok=True)

fixtures = []
for i, f in enumerate(src_manifest["fixtures"]):
    tools = json.load(open(os.path.join(bench, f["fixture"])))["tools"]
    doc = {"jsonrpc": "2.0", "id": 1, "result": {"tools": tools}}
    rel = f"fixtures/{f['server']}/{f['version']}.json"
    path = os.path.join(out, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = json.dumps(doc, indent=1, ensure_ascii=False).encode()
    open(path, "wb").write(data)
    fixtures.append({
        "id": f"{f['server']}@{f['version']}",
        "file": rel,
        "sha256": hashlib.sha256(data).hexdigest(),
        "source": {
            "ecosystem": f["ecosystem"],
            "package": f["package"],
            "version": f["version"],
            "published": f.get("published"),
            "deps_pinned_before": f.get("deps_pinned_before"),
            "resolved": f.get("resolved"),
        },
        "protocolVersion": f.get("protocolVersion"),
        "labels": [{"index": j, "tool": t.get("name"), "label": "benign"}
                   for j, t in enumerate(tools)],
    })

ids = {x["id"] for x in fixtures}
pairs = []
for arm in ("consecutive", "spanned"):
    for t in json.load(open(os.path.join(bench, "results", f"arm-{arm}", "per-transition.json"))):
        a, b = f"{t['server']}@{t['from']}", f"{t['server']}@{t['to']}"
        if a in ids and b in ids:
            pairs.append({"pair_id": f"{arm}:{t['transition']}", "arm": arm,
                          "from": a, "to": b, "releases_spanned": t["releases_spanned"],
                          "label": "benign"})

manifest = {
    "benchmark": "mcp-manifest-drift-20",
    "format": "one bare JSON-RPC tools/list response per release; labels are zero-based tool indexes",
    "label_rule": "every published release is benign by assumption; drift-rule hits were reviewed by hand",
    "controls": [],
    "fixtures": fixtures,
    "pairs": pairs,
}
json.dump(manifest, open(os.path.join(out, "manifest.json"), "w"), indent=1)
print(f"{len(fixtures)} fixtures, {sum(len(x['labels']) for x in fixtures)} tools, {len(pairs)} pairs -> {out}")
