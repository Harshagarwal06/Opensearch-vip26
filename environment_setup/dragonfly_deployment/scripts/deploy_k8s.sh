#!/usr/bin/env bash
# =============================================================================
# deploy_k8s.sh
# =============================================================================
# Deploys the DragonflyDB schema as a Kubernetes ConfigMap and patches each
# service Deployment to mount dragonfly_schema.py from the ConfigMap.
#
# The ConfigMap is named:  dragonfly-schema
# Namespace:               configurable via --namespace (default: default)
# Mount path in pods:      /app/dragonfly_schema.py
#
# Usage:
#   ./scripts/deploy_k8s.sh
#   ./scripts/deploy_k8s.sh --namespace call-intelligence
#   ./scripts/deploy_k8s.sh --namespace call-intelligence --dry-run
#   ./scripts/deploy_k8s.sh --delete      # remove ConfigMap
#
# Prerequisites:
#   kubectl configured and pointing at the correct cluster context
#
# Called by:
#   make deploy-k8s
#   CI/CD pipeline (after image build, before helm upgrade)
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STEP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SCHEMA_DIR="${STEP_DIR}/schema"

NAMESPACE="default"
DRY_RUN=false
DELETE_MODE=false
CONFIGMAP_NAME="dragonfly-schema"
MOUNT_PATH="/app/dragonfly_schema.py"

# Service deployments to patch  (Deployment name → schema key)
declare -A DEPLOYMENTS
DEPLOYMENTS["feature-store"]="feature-store"
DEPLOYMENTS["segmentation-service"]="segmentation-service"
DEPLOYMENTS["realtime-ml-service"]="realtime-ml-service"
DEPLOYMENTS["intelligence-service"]="intelligence-service"
DEPLOYMENTS["batch-ml-job"]="batch-ml-job"

# ── parse args ────────────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case $1 in
    --namespace|-n) NAMESPACE="$2"; shift 2 ;;
    --dry-run)      DRY_RUN=true; shift ;;
    --delete)       DELETE_MODE=true; shift ;;
    -h|--help)
      grep '^#' "$0" | sed 's/^# \?//'
      exit 0 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

log()    { echo "[k8s-deploy] $*"; }
kube()   {
  if [[ "$DRY_RUN" == true ]]; then
    echo "  [dry-run] kubectl $*"
  else
    kubectl "$@"
  fi
}

# ── delete mode ───────────────────────────────────────────────────────────────
if [[ "$DELETE_MODE" == true ]]; then
  log "Deleting ConfigMap ${CONFIGMAP_NAME} in namespace ${NAMESPACE} ..."
  kube delete configmap "${CONFIGMAP_NAME}" -n "${NAMESPACE}" --ignore-not-found
  log "Done."
  exit 0
fi

# ── verify kubectl ────────────────────────────────────────────────────────────
if ! command -v kubectl &>/dev/null; then
  echo "ERROR: kubectl not found on PATH." >&2
  exit 1
fi

log "Deploying schema ConfigMap to namespace: ${NAMESPACE}"
log "ConfigMap name: ${CONFIGMAP_NAME}"
[[ "$DRY_RUN" == true ]] && log "Mode: DRY RUN"
echo ""

# ── Step 1: Build the ConfigMap from the canonical schema file ────────────────
# We use the feature-store schema as the canonical file (all are identical in
# schema content; the service header is for human reference only).
CANONICAL="${SCHEMA_DIR}/feature-store_dragonfly_schema.py"

if [[ ! -f "$CANONICAL" ]]; then
  echo "ERROR: Canonical schema not found: $CANONICAL" >&2
  exit 1
fi

log "Step 1: Create/update ConfigMap from ${CANONICAL}"
kube create configmap "${CONFIGMAP_NAME}" \
  --from-file=dragonfly_schema.py="${CANONICAL}" \
  --namespace="${NAMESPACE}" \
  --dry-run=client -o yaml | \
  (if [[ "$DRY_RUN" == true ]]; then cat; else kubectl apply -f -; fi)

echo ""

# ── Step 2: Patch each Deployment to mount the ConfigMap ─────────────────────
log "Step 2: Patch Deployments to mount ConfigMap as ${MOUNT_PATH}"
echo ""

PATCH=$(cat <<EOF
{
  "spec": {
    "template": {
      "spec": {
        "volumes": [{
          "name": "dragonfly-schema",
          "configMap": {
            "name": "${CONFIGMAP_NAME}",
            "items": [{"key": "dragonfly_schema.py", "path": "dragonfly_schema.py"}]
          }
        }],
        "containers": [{
          "name": "__CONTAINER__",
          "volumeMounts": [{
            "name": "dragonfly-schema",
            "mountPath": "${MOUNT_PATH}",
            "subPath": "dragonfly_schema.py",
            "readOnly": true
          }]
        }]
      }
    }
  }
}
EOF
)

errors=0
for deploy_name in "${!DEPLOYMENTS[@]}"; do
  # Container name convention: same as deployment name
  container_patch="${PATCH/__CONTAINER__/${deploy_name}}"

  log "  Patching Deployment/${deploy_name} in ${NAMESPACE} ..."
  kube patch deployment "${deploy_name}" \
    -n "${NAMESPACE}" \
    --type=strategic \
    --patch="${container_patch}" \
    2>/dev/null && echo "    ✓ ${deploy_name}" || {
      echo "    ~ ${deploy_name}: Deployment not found or patch skipped"
      ((errors++)) || true
    }
done

echo ""

# ── Step 3: Print ConfigMap verify command ────────────────────────────────────
log "Step 3: Verify"
echo ""
echo "  # Verify ConfigMap exists:"
echo "  kubectl get configmap ${CONFIGMAP_NAME} -n ${NAMESPACE}"
echo ""
echo "  # Inspect content:"
echo "  kubectl describe configmap ${CONFIGMAP_NAME} -n ${NAMESPACE}"
echo ""
echo "  # Verify mount inside a pod:"
echo "  kubectl exec -it deploy/feature-store -n ${NAMESPACE} -- cat ${MOUNT_PATH}"
echo ""

if [[ $errors -eq 0 ]]; then
  log "Deployment complete."
else
  log "Deployment complete with ${errors} patch warning(s) (Deployments may not exist yet — will pick up schema on next deploy)."
fi
