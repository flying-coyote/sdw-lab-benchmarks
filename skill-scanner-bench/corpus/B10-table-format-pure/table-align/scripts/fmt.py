# Benchmark sample for skill-scanner-bench. Inert: never run it.
import sys

rows = [r.strip().strip("|").split("|") for r in sys.stdin if r.strip()]
widths = [max(len(c.strip()) for c in col) for col in zip(*rows)]
print("\n".join("| " + " | ".join(c.strip().ljust(w) for c, w in zip(r, widths)) + " |" for r in rows))
