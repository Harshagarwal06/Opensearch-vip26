#!/usr/bin/env bash
# wsl-copy-and-run.sh
#
# FROM GIT (recommended — clone once, pull on updates):
#   First run:  bash wsl-copy-and-run.sh --git https://github.com/ORG/REPO.git
#   Update:     bash wsl-copy-and-run.sh --git https://github.com/ORG/REPO.git
#   Rebuild:    bash wsl-copy-and-run.sh --git https://github.com/ORG/REPO.git --rebuild
#
# FROM WINDOWS PATH (local dev, no remote):
#   bash /mnt/c/Verint/Project2/Opensearch-vip26/scripts/wsl-copy-and-run.sh
#   bash /mnt/c/.../scripts/wsl-copy-and-run.sh --rebuild
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

# Parse args: [--git <url>] [--rebuild]
GIT_REPO=""
REBUILD=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --git)     GIT_REPO="${2:-}"; shift 2 ;;
    --rebuild) REBUILD="1"; shift ;;
    *)         shift ;;
  esac
done

WIN_SRC="/mnt/c/Verint/Project2/Opensearch-vip26"
WSL_DEST="${HOME}/projects/opensearch-vip26"

# ── 1. Prerequisite check ─────────────────────────────────────────────────────
echo "▶ Checking prerequisites…"
MISSING=0
NEED_GIT=0
[[ -n "$GIT_REPO" ]] && NEED_GIT=1
for cmd in podman podman-compose python3 curl; do
  if command -v "$cmd" &>/dev/null; then echo "  ✓ $cmd"
  else echo "  ✗ $cmd  ← not found"; MISSING=1; fi
done
if [[ $NEED_GIT -eq 1 ]]; then
  if command -v git &>/dev/null; then echo "  ✓ git"
  else echo "  ✗ git  ← not found  (sudo apt-get install -y git)"; MISSING=1; fi
else
  if command -v rsync &>/dev/null; then echo "  ✓ rsync"
  else echo "  ✗ rsync  ← not found  (sudo apt-get install -y rsync)"; MISSING=1; fi
fi
if [[ $MISSING -eq 1 ]]; then
  echo ""
  echo "Install missing tools:"
  echo "  sudo apt-get install -y podman git rsync curl ; pip install podman-compose"
  exit 1
fi

# ── 2. Source: git clone/pull  OR  rsync from Windows path ───────────────────
echo ""
if [[ -n "$GIT_REPO" ]]; then
  if [[ -d "$WSL_DEST/.git" ]]; then
    echo "▶ Pulling latest from git…"
    git -C "$WSL_DEST" pull --ff-only
  else
    echo "▶ Cloning $GIT_REPO  →  $WSL_DEST"
    git clone "$GIT_REPO" "$WSL_DEST"
  fi
  echo "  Source: git"
else
  echo "▶ Syncing  $WIN_SRC  →  $WSL_DEST  (rsync)"
  mkdir -p "$WSL_DEST"
  rsync -a --delete \
    --exclude='.git/' \
    --exclude='__pycache__/' \
    --exclude='*.pyc' \
    --exclude='.venv/' \
    --exclude='*.egg-info/' \
    --exclude='dist/' \
    --exclude='build/' \
    "$WIN_SRC/" "$WSL_DEST/"
  echo "  Sync complete."
fi

# ── 3. Enter WSL project directory ────────────────────────────────────────────
cd "$WSL_DEST"

# ── 4. Schema validation (fast, no engine needed) ────────────────────────────
echo ""
echo "▶ Validating Avro schemas…"
python3 environment_setup/kafka_deployment/scripts/validate_schemas.py
python3 environment_setup/kafka_deployment/scripts/check_compatibility.py

# ── 5. Build all service images ───────────────────────────────────────────────
echo ""
if [[ -n "$REBUILD" ]]; then
  echo "▶ Rebuilding all images (--no-cache)…"
  podman-compose -f podman-compose.yaml build --no-cache
else
  echo "▶ Building service images (incremental)…"
  podman-compose -f podman-compose.yaml build
fi

# ── 6. Start the full stack ───────────────────────────────────────────────────
echo ""
echo "▶ Starting full application stack…"
podman-compose -f podman-compose.yaml up -d

# ── 7. Wait for Kafka to be healthy ───────────────────────────────────────────
echo ""
echo "▶ Waiting for Kafka to be ready…"
for i in $(seq 1 40); do
  if podman exec kafka /opt/kafka/bin/kafka-topics.sh \
       --bootstrap-server localhost:9092 --list >/dev/null 2>&1; then
    echo "  Kafka ready."
    break
  fi
  printf "  attempt %d/40…\r" "$i"
  sleep 3
done

# ── 8. Wait for OpenSearch to be healthy ──────────────────────────────────────
echo "▶ Waiting for OpenSearch…"
for i in $(seq 1 40); do
  if curl -fsS http://localhost:9200/_cluster/health >/dev/null 2>&1; then
    echo "  OpenSearch ready."
    break
  fi
  printf "  attempt %d/40…\r" "$i"
  sleep 3
done

# ── 9. Summary ────────────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Stack is RUNNING in:  $WSL_DEST"
echo ""
echo "  API Gateway       → http://localhost:9000"
echo "  Ingestion Service → http://localhost:8010"
echo "  Realtime ML       → http://localhost:8005"
echo "  LLM Service       → http://localhost:8011"
echo "  Monitoring        → http://localhost:8020"
echo "  Feature Store     → http://localhost:9005"
echo "  OpenSearch        → http://localhost:9200"
echo "  Kafka broker      → localhost:9092"
echo "  DragonflyDB       → localhost:6379"
echo ""
echo "  Follow logs : podman-compose -f $WSL_DEST/podman-compose.yaml logs -f"
echo "  Stop stack  : podman-compose -f $WSL_DEST/podman-compose.yaml down"
echo "  Rebuild     : bash $WIN_SRC/scripts/wsl-copy-and-run.sh --rebuild"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
