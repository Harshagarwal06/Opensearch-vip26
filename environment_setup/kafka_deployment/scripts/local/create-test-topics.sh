#!/usr/bin/env bash
# Create all V1 Kafka topics (primary pipeline + DLQ)
set -euo pipefail
ENGINE="${1:-podman}"
EXEC="$ENGINE exec"
BOOTSTRAP="kafka:29092"

# Primary pipeline topics (6 partitions)
PRIMARY_TOPICS=(
  call-transcripts
  call-segments
  ml-enriched-segments
  intelligent-segments
  llm-tasks
  llm-results
)
for topic in "${PRIMARY_TOPICS[@]}"; do
  $EXEC kafka kafka-topics --bootstrap-server "$BOOTSTRAP" --create --if-not-exists \
    --topic "$topic" --partitions 6 --replication-factor 1
  echo "Created/verified topic: $topic"
done

# Dead-Letter Queue topics (3 partitions)
DLQ_TOPICS=(
  segmentation-dlq
  realtime-ml-dlq
  intelligence-dlq
  llm-dlq
)
for topic in "${DLQ_TOPICS[@]}"; do
  $EXEC kafka kafka-topics --bootstrap-server "$BOOTSTRAP" --create --if-not-exists \
    --topic "$topic" --partitions 3 --replication-factor 1
  echo "Created/verified DLQ topic: $topic"
done
