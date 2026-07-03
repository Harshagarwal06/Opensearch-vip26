#!/usr/bin/env bash
# =============================================================================
# sync_schema.sh
# =============================================================================
# Manages schema distribution from dragonfly_schema_step to services.
#
# ARCHITECTURE:
#   dragonfly_schema_step owns ALL schema definitions.
#   Services do NOT own or commit dragonfly_schema.py.
#   Schema reaches services in two ways:
#
#   1. Container builds (CI/CD):
#      Each Dockerfile does:
#        COPY environment_setup/dragonfly_deployment/schema/{svc}_dragonfly_schema.py /app/dragonfly_schema.py
#      Build command must run from project root:
#        podman build -f services/{svc}/Dockerfile .
#
#   2. Local Python execution (no Docker):
#      Set PYTHONPATH to the schema folder before running any service:
#        export PYTHONPATH=<project_root>/environment_setup/dragonfly_deployment/schema
#        python consumer.py
#      OR run:  source scripts/sync_schema.sh --env
#      which exports PYTHONPATH for the current shell session.
#
# Usage:
#   ./scripts/sync_schema.sh              # print PYTHONPATH export instructions
#   ./scripts/sync_schema.sh --env        # export PYTHONPATH in current shell
#                                           (must be sourced: source sync_schema.sh --env)
#   ./scripts/sync_schema.sh --dry-run    # show what COPY commands do
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STEP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SCHEMA_DIR="${STEP_DIR}/schema"

ENV_MODE=false
DRY_RUN=false

while [[ $# -gt 0 ]]; do
  case $1 in
    --env)      ENV_MODE=true; shift ;;
    --dry-run)  DRY_RUN=true; shift ;;
    -h|--help)
      grep '^#' "$0" | sed 's/^# \?//'
      exit 0 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

log() { echo "[schema] $*"; }

# ── --env mode: export PYTHONPATH for the current shell ──────────────────────
if [[ "$ENV_MODE" == true ]]; then
  export PYTHONPATH="${SCHEMA_DIR}${PYTHONPATH:+:$PYTHONPATH}"
  log "PYTHONPATH set → ${SCHEMA_DIR}"
  log "Services can now: from dragonfly_schema import Keys, TTL"
  return 0 2>/dev/null || true
fi

# ── default: print usage instructions ────────────────────────────────────────
echo ""
echo "  dragonfly_schema_step — schema distribution"
echo "  ─────────────────────────────────────────────────────────────────────"
echo ""
echo "  Schema folder:"
echo "    ${SCHEMA_DIR}"
echo ""
echo "  For LOCAL Python execution (no Docker):"
echo "    export PYTHONPATH=${SCHEMA_DIR}"
echo "    python services/segmentation-service/consumer.py"
echo ""
echo "  Or source this script once in your shell:"
echo "    source scripts/sync_schema.sh --env"
echo ""
echo "  For CONTAINER builds (run from project root):"

declare -A SERVICE_MAP
SERVICE_MAP["feature-store"]="feature-store"
SERVICE_MAP["segmentation-service"]="segmentation-service"
SERVICE_MAP["realtime-ml-service"]="realtime-ml-service"
SERVICE_MAP["intelligence-service"]="intelligence-service"
SERVICE_MAP["batch-ml-job"]="batch-ml-job"

for key in "${!SERVICE_MAP[@]}"; do
  svc_dir="${SERVICE_MAP[$key]}"
  src="environment_setup/dragonfly_deployment/schema/${key}_dragonfly_schema.py"
  echo "    podman build -f services/${svc_dir}/Dockerfile . -t ${svc_dir}"
  if [[ "$DRY_RUN" == true ]]; then
    echo "      [Dockerfile COPY] ${src} → /app/dragonfly_schema.py"
  fi
done

echo ""
echo "  Schema files in schema/:"
for f in "${SCHEMA_DIR}"/*_dragonfly_schema.py; do
  echo "    $(basename "$f")"
done
echo ""

