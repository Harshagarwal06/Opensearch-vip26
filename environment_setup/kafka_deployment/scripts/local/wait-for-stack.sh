#!/usr/bin/env bash
set -euo pipefail
ENGINE="${1:-podman}"
EXEC="$ENGINE exec"
for i in $(seq 1 60); do
  if $EXEC kafka kafka-topics --bootstrap-server kafka:29092 --list >/dev/null 2>&1; then
    echo "Kafka is ready"
    break
  fi
  sleep 2
 done
for i in $(seq 1 60); do
  if curl -fsS http://localhost:8081/subjects >/dev/null; then
    echo "Schema Registry is ready"
    exit 0
  fi
  sleep 2
 done
 echo "Timed out waiting for stack" >&2; exit 1
