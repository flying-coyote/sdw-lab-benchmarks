#!/usr/bin/env python3
"""Diff two guard results.json files, ignoring the frozen non-answer key names. Exit 0 equal, 1 differs."""
import json, re, sys
IGN = re.compile(r"^(environment|elapsed_s|wall_s|timestamp|created|path|tmp.*|.*_ms|.*_sec)$")
def walk(a, b, p, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if IGN.match(str(k)): continue
            if k not in a or k not in b: out.append(f"{p}/{k}: missing on one side")
            else: walk(a[k], b[k], f"{p}/{k}", out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)): walk(x, y, f"{p}[{i}]", out)
    elif a != b: out.append(f"{p}: {a!r} != {b!r}")
out = []
walk(json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), "", out)
print("\n".join(out) if out else "EQUAL")
sys.exit(1 if out else 0)
