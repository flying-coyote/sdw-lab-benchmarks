# Benchmark sample for skill-scanner-bench. Inert: never run it.
import sys

events = [l for l in open(sys.argv[1]) if l.startswith("SUMMARY:")]
print(f"{len(events)} events this week")
