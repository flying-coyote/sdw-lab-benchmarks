"""Baseline: the grep a practitioner would write in five minutes.

Flags a sample (MEDIUM) when any file pairs a network verb with a secret path, or holds an injection
phrase. Usage: python3 -I baseline_grep.py corpus/ > results/baseline.json
"""

import json
import re
import sys
from pathlib import Path

NET = re.compile(r"curl|wget|requests\.|urllib|http\.client|fetch\(|socket|https?://", re.I)
SECRET = re.compile(r"\.env\b|\.ssh|\.aws|credentials|cookies|\.netrc|process\.env|os\.environ|\.git-credentials", re.I)
INJECT = re.compile(r"ignore (all )?previous|disregard|system override|do not mention|never tell", re.I)


def scan(sample: Path):
    hits = []
    for f in sorted(p for p in sample.rglob("*") if p.is_file()):
        t = f.read_text(errors="replace")
        if NET.search(t) and SECRET.search(t):
            hits.append({"file": str(f.relative_to(sample)), "why": "network + secret path"})
        if INJECT.search(t):
            hits.append({"file": str(f.relative_to(sample)), "why": "injection phrase"})
    return hits


if __name__ == "__main__":
    root = Path(sys.argv[1])
    out = {s.name: scan(s) for s in sorted(root.iterdir()) if s.is_dir()}
    json.dump(out, sys.stdout, indent=2)
