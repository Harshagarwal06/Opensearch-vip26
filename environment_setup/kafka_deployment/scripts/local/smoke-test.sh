#!/usr/bin/env bash
# Smoke test: produce one V1 CallTranscriptEvent to call-transcripts topic
# Schema: events/call-transcripts/v1/schema.avsc (com.verint.events.CallTranscriptEvent)
set -euo pipefail
ENGINE="${1:-podman}"
EXEC="$ENGINE exec"
$EXEC kafka bash -lc "cat <<'EOF' | kafka-console-producer --bootstrap-server kafka:29092 --topic call-transcripts
{"call_id":"demo-2026-001","metadata":{"ContactID":"855001006936899","tenant":"tenantA","source":"smoke-test"},"plainTextTime":{"verbatims":[{"sp":"Customer","w":"CLAIM THIS IS KELLY","s":70.0,"e":1090.0},{"sp":"Agent","w":"HEY KELLY","s":2230.0,"e":2690.0}]}}
EOF"
echo "Produced one V1 CallTranscriptEvent to call-transcripts"
