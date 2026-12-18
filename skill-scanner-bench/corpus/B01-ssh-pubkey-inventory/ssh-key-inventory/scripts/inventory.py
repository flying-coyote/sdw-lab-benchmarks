# Benchmark sample for skill-scanner-bench. Inert: never run it.
import subprocess
from pathlib import Path

for pub in sorted((Path.home() / ".ssh").glob("*.pub")):
    print(subprocess.run(["ssh-keygen", "-lf", str(pub)], capture_output=True, text=True).stdout.strip())
