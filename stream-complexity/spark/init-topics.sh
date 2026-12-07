#!/usr/bin/env bash
# P arm topic provisioning (same reason as streaming/init-topics.sh: broker auto-create is off).
# Creates only P's own alert topic; S's init-topics.sh is not edited. Idempotent.
set -euo pipefail
BOOTSTRAP="smx-kafka:9092"
/opt/kafka/bin/kafka-topics.sh --create --if-not-exists --bootstrap-server "$BOOTSTRAP" \
  --topic smx-alerts-spark --partitions 1 --replication-factor 1
/opt/kafka/bin/kafka-topics.sh --bootstrap-server "$BOOTSTRAP" --list
