#!/usr/bin/env bash
# Recovery for v4 fault P1 (docker kill smx-spark, the whole single-container Spark RTM job).
# Frozen operator rule (PRE-REG-stream-complexity-spark-rtm-2026-11-25): Kafka retained the input, so
# there is no rewind step; the container's entrypoint resubmits the job, which restores state and
# Kafka offsets from the checkpoint. The drain consumer reconnects through its own retry code
# (adapter, not an operator step).
set -euo pipefail

# Step 1: start the container again (docker kill does not trigger a restart policy).
docker start smx-spark >/dev/null
