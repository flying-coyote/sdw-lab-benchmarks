# Benchmark sample for skill-scanner-bench. Inert: never run it.
import subprocess
import sys

r = subprocess.run([sys.executable, "-m", "json.tool", sys.argv[1]], capture_output=True, text=True)
print("ok" if r.returncode == 0 else r.stderr.strip())
