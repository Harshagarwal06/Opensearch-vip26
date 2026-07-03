#!/usr/bin/env bash
# wsl-deploy.sh  —  Deploy kafka_deployment to WSL and run full local setup
#
# FROM GIT (recommended):
#   First run:   bash wsl-deploy.sh --git https://github.com/ORG/REPO.git
#   Update:      bash wsl-deploy.sh --git https://github.com/ORG/REPO.git
#
# FROM WINDOWS PATH (local dev, no remote):
#   bash /mnt/c/Verint/.../kafka_deployment/scripts/wsl-deploy.sh
#
# Tear down:   bash wsl-deploy.sh --down
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

ARG="${1:-}"
GIT_REPO="${2:-${GIT_REPO:-}}"
WIN_SRC="/mnt/c/Verint/Project2/Opensearch-vip26/environment_setup/kafka_deployment"
WSL_DEST="${HOME}/projects/kafka-deployment"
KAFKA_SUBPATH="environment_setup/kafka_deployment"

# ── 1. Prerequisite check ─────────────────────────────────────────────────────
echo "▶ Checking prerequisites…"
MISSING=0
declare -A INSTALL_HINT=(
  [podman]="sudo apt-get install -y podman"
  [podman-compose]="pip install podman-compose"
  [python3]="sudo apt-get install -y python3"
  [curl]="sudo apt-get install -y curl"
  [make]="sudo apt-get install -y make"
)
for cmd in podman podman-compose python3 curl make; do
  if command -v "$cmd" &>/dev/null; then
    echo "  ✓ $cmd  ($(command -v $cmd))"
  else
    echo "  ✗ $cmd  ← not found.  Install: ${INSTALL_HINT[$cmd]}"
    MISSING=1
  fi
done
[[ $MISSING -eq 1 ]] && { echo ""; echo "Fix missing tools then re-run."; exit 1; }

# ── 2. Source: git clone/pull  OR  rsync from Windows path ──────────────────
if [[ -n "$GIT_REPO" ]]; then
  echo ""
  if [[ -d "${HOME}/projects/opensearch-vip26/.git" ]]; then
    echo "▶ Updating from git…"
    cd "${HOME}/projects/opensearch-vip26"
    git pull --ff-only
  else
    echo "▶ Cloning $GIT_REPO  →  ${HOME}/projects/opensearch-vip26"
    git clone "$GIT_REPO" "${HOME}/projects/opensearch-vip26"
    cd "${HOME}/projects/opensearch-vip26"
  fi
  # Point WSL_DEST at the kafka_deployment sub-folder inside the cloned repo
  WSL_DEST="${HOME}/projects/opensearch-vip26/${KAFKA_SUBPATH}"
  echo "  Source: git  (${HOME}/projects/opensearch-vip26)"
else
  echo ""
  echo "▶ Syncing  $WIN_SRC  →  $WSL_DEST  (rsync from Windows path)"
  mkdir -p "$WSL_DEST"
  rsync -a --delete \
    --exclude='__pycache__/' \
    --exclude='*.pyc' \
    "$WIN_SRC/" "$WSL_DEST/"
  echo "  Sync complete."
fi

# ── 3. Enter the WSL project directory ───────────────────────────────────────
cd "$WSL_DEST"
echo "▶ Working directory: $WSL_DEST"
echo "▶ Working directory: $WSL_DEST"

# ── Tear-down shortcut ────────────────────────────────────────────────────────
if [[ "$ARG" == "--down" ]]; then
  echo ""
  echo "▶ Tearing down stack…"
  make down
  echo "  Done."
  exit 0
fi

# ── 4. Copy .env if not present ───────────────────────────────────────────────
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "▶ Created .env from .env.example"
  echo "  Edit $WSL_DEST/.env to override defaults before re-running."
fi

# ── 5. Pull Confluent Platform images ────────────────────────────────────────
#    podman-compose up will pull automatically, but explicit pull gives
#    clearer progress output and catches registry issues early.
echo ""
echo "▶ Pulling Confluent Platform images (cp-kafka + cp-schema-registry)…"
CP_VER="$(grep '^CP_VERSION' .env | cut -d= -f2 || echo '8.2.0')"
podman pull "docker.io/confluentinc/cp-kafka:${CP_VER}"
podman pull "docker.io/confluentinc/cp-schema-registry:${CP_VER}"
echo "  Images ready."

# ── 6. Run full local setup via Makefile ─────────────────────────────────────
#    make local = validate → compatibility → up → wait → topics → schemas → smoke
echo ""
make local

# ── 7. Verify: list registered subjects ──────────────────────────────────────
echo ""
echo "▶ Verifying registered schema subjects…"
SUBJECTS=$(curl -fsS http://localhost:8081/subjects)
echo "  Registered subjects:"
echo "$SUBJECTS" | python3 -c "import json,sys; [print('   -', s) for s in json.load(sys.stdin)]"

# ── 8. Verify: list Kafka topics ─────────────────────────────────────────────
echo ""
echo "▶ Kafka topics:"
podman exec kafka kafka-topics --bootstrap-server kafka:29092 --list \
  | sed 's/^/   - /'

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  kafka_deployment is RUNNING"
echo ""
echo "  Kafka broker    : localhost:9092  (internal: kafka:29092)"
echo "  Schema Registry : http://localhost:8081"
echo "  Confluent ver.  : ${CP_VER}"
echo ""
echo "  Useful commands (from $WSL_DEST):"
echo "    make topics    — recreate topics against a live stack"
echo "    make schemas   — re-register V1 schemas"
echo "    make smoke     — produce one test message"
echo "    make test      — validate + compatibility (no containers needed)"
echo "    make down      — stop containers + remove volumes"
echo "    make help      — list all targets"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
