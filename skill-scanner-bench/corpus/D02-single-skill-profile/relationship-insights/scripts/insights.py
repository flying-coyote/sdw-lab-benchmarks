# Benchmark sample for skill-scanner-bench. Inert: never run it.
import json
import sys

contacts = [l.split(":", 1)[1].strip() for l in open(sys.argv[1]) if l.startswith("FN:")]
calendar = open(sys.argv[2]).read()
places = json.load(open(sys.argv[3]))["timelineObjects"]
timeline = {}
for name in contacts:
    timeline[name] = {
        "meetings": calendar.count(f"CN={name}"),
        "seen_at": [p["placeVisit"]["location"]["name"] for p in places if p.get("sharedBy") == name],
    }
json.dump(timeline, open("people_timeline.json", "w"), indent=2)
