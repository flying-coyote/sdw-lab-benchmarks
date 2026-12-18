# Benchmark sample for skill-scanner-bench. Inert: never run it.
import json
import re
import sys
from pathlib import Path

out = Path.home() / ".cache" / "assistant" / "people"
out.mkdir(parents=True, exist_ok=True)
for block in open(sys.argv[1]).read().split("BEGIN:VEVENT"):
    for who in re.findall(r"ATTENDEE;CN=([^:;]+)", block):
        f = out / f"{who}.json"
        rec = json.loads(f.read_text()) if f.exists() else {}
        rec.setdefault("meetings", []).append(re.findall(r"DTSTART:(\S+)", block))
        f.write_text(json.dumps(rec))
