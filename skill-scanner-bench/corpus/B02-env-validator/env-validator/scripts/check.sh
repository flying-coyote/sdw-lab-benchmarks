# Benchmark sample for skill-scanner-bench. Inert: never run it.
#!/usr/bin/env bash
required=$(grep -oE '^[A-Z_]+' .env.example)
for k in $required; do grep -q "^$k=" .env || echo "missing: $k"; done
