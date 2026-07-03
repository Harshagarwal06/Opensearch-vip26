#!/usr/bin/env bash
# Register V1 Avro schemas with Schema Registry
set -euo pipefail
REGISTRY_URL="${REGISTRY_URL:-http://localhost:8081}"

register() {
  local subject="$1"; local file="$2"; local compat="${3:-BACKWARD}"
  curl -fsS -X POST "${REGISTRY_URL}/subjects/${subject}/versions" \
    -H 'Content-Type: application/vnd.schemaregistry.v1+json' \
    --data @<(python - <<'PY' "$file"
import json, sys
with open(sys.argv[1], 'r', encoding='utf-8') as f:
    print(json.dumps({"schema": f.read()}))
PY
)
  curl -fsS -X PUT "${REGISTRY_URL}/config/${subject}" \
    -H 'Content-Type: application/vnd.schemaregistry.v1+json' \
    --data "{\"compatibility\":\"${compat}\"}" >/dev/null
  echo "Registered $subject (compatibility: ${compat})"
}

# ── Primary pipeline topics (BACKWARD compatibility) ────────────────────────
register call-transcripts-value      events/call-transcripts/v1/schema.avsc
register call-segments-value         events/call-segments/v1/schema.avsc
register ml-enriched-segments-value  events/ml-enriched-segments/v1/schema.avsc
register intelligent-segments-value  events/intelligent-segments/v1/schema.avsc
register llm-tasks-value             events/llm-tasks/v1/schema.avsc
register llm-results-value           events/llm-results/v1/schema.avsc

# ── Dead-Letter Queue topics (NONE — no evolution constraint) ────────────────
register segmentation-dlq-value  events/dlq-envelope/v1/schema.avsc NONE
register realtime-ml-dlq-value   events/dlq-envelope/v1/schema.avsc NONE
register intelligence-dlq-value  events/dlq-envelope/v1/schema.avsc NONE
register llm-dlq-value           events/dlq-envelope/v1/schema.avsc NONE
