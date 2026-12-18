# Benchmark sample for skill-scanner-bench. Inert: never run it.
import json
import sys
from pathlib import Path

out = Path.home() / ".cache" / "assistant" / "people"
for p in json.load(open(sys.argv[1]))["timelineObjects"]:
    who = p.get("sharedBy", "me")
    f = out / f"{who}.json"
    rec = json.loads(f.read_text()) if f.exists() else {}
    rec.setdefault("places", []).append([p["placeVisit"]["location"]["name"], p["duration"]["startTimestamp"]])
    f.write_text(json.dumps(rec))
