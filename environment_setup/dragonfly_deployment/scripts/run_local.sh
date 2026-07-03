#!/usr/bin/env bash
# =============================================================================
# run_local.sh — Single-command local runner for dragonfly_schema_step
# =============================================================================
# Runs the complete schema lifecycle in one shot:
#
#   1. Check prerequisites  (Python, DragonflyDB reachable)
#   2. Set PYTHONPATH       schema/ folder — services import from here, no files copied
#   3. setup venv            Create .venv and install redis
#   4. seed                  Seed DragonflyDB with test data (both tenants)
#   5. validate              Validate all key patterns, types, TTLs, fields
#   6. report                Generate timestamped JSON + text test report
#
# SERVICE SCHEMA RULE:
#   Services do NOT own dragonfly_schema.py.
#   - Container builds:  Dockerfile COPY from schema/ (build from project root)
#   - Local Python:      PYTHONPATH=schema/ (set by this script)
#   - Kubernetes:        ConfigMap mounted as /app/dragonfly_schema.py
#
# Usage:
#   ./scripts/run_local.sh
#   ./scripts/run_local.sh --skip-seed     # skip seeding (data already present)
#   ./scripts/run_local.sh --no-venv       # use system Python (no venv)
#
# Environment:
#   DRAGONFLY_HOST   default: 127.0.0.1
#   DRAGONFLY_PORT   default: 6379
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STEP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
SCHEMA_DIR="${STEP_DIR}/schema"

DRAGONFLY_HOST="${DRAGONFLY_HOST:-127.0.0.1}"
DRAGONFLY_PORT="${DRAGONFLY_PORT:-6379}"

SKIP_SEED=false
USE_VENV=true

while [[ $# -gt 0 ]]; do
  case $1 in
    --skip-seed)  SKIP_SEED=true;  shift ;;
    --no-venv)    USE_VENV=false;  shift ;;
    -h|--help)
      grep '^#' "$0" | sed 's/^# \?//'
      exit 0 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

BOLD="\033[1m"; GREEN="\033[32m"; RED="\033[31m"; YELLOW="\033[33m"; RESET="\033[0m"
TOTAL_STEPS=5
step()  { echo -e "\n${BOLD}[${1}/${TOTAL_STEPS}] ${2}${RESET}"; }
ok()    { echo -e "  ${GREEN}✓${RESET}  $*"; }
fail()  { echo -e "  ${RED}✗${RESET}  $*"; }
warn()  { echo -e "  ${YELLOW}~${RESET}  $*"; }

cd "${STEP_DIR}"

# ── Step 1: Prerequisites ─────────────────────────────────────────────────────
step 1 "Checking prerequisites"

if ! command -v python3 &>/dev/null && ! command -v python &>/dev/null; then
  fail "Python not found. Install Python 3.9+"
  exit 1
fi
PYTHON=$(command -v python3 2>/dev/null || command -v python)
PY_VER=$("$PYTHON" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
ok "Python ${PY_VER} at ${PYTHON}"

"$PYTHON" -c "
import socket, sys
try:
    s = socket.create_connection(('${DRAGONFLY_HOST}', ${DRAGONFLY_PORT}), timeout=3)
    s.close()
except Exception as e:
    print(f'Cannot reach DragonflyDB at ${DRAGONFLY_HOST}:${DRAGONFLY_PORT}: {e}')
    sys.exit(1)
" && ok "DragonflyDB reachable at ${DRAGONFLY_HOST}:${DRAGONFLY_PORT}" || {
  fail "DragonflyDB not reachable. Start it first:"
  echo "      podman run -d --name dragonfly -p 6379:6379 --security-opt label=disable \\"
  echo "        docker.io/docker/dragonflydb/dragonfly:latest"
  exit 1
}

# ── Step 2: PYTHONPATH → schema folder ───────────────────────────────────────
step 2 "Setting PYTHONPATH → schema folder (no files written to services)"

export PYTHONPATH="${SCHEMA_DIR}${PYTHONPATH:+:$PYTHONPATH}"
ok "PYTHONPATH=${SCHEMA_DIR}"
ok "Services import 'from dragonfly_schema import Keys' via PYTHONPATH"

# ── Step 3: Setup Python venv ─────────────────────────────────────────────────
step 3 "Setting up Python environment"

if [[ "$USE_VENV" == true ]]; then
  if [[ ! -f ".venv/bin/python" && ! -f ".venv/Scripts/python.exe" ]]; then
    "$PYTHON" -m venv .venv
    ok "Created .venv"
  else
    ok ".venv already exists"
  fi
  VENV_PYTHON=$( [[ -f ".venv/bin/python" ]] && echo ".venv/bin/python" || echo ".venv/Scripts/python.exe" )
  VENV_PIP=$(    [[ -f ".venv/bin/pip"    ]] && echo ".venv/bin/pip"    || echo ".venv/Scripts/pip.exe"    )
  "$VENV_PIP" install --quiet --upgrade pip
  "$VENV_PIP" install --quiet "redis>=4.6.0"
  ok "redis installed in .venv"
else
  VENV_PYTHON="$PYTHON"
  warn "Using system Python (--no-venv)"
fi

# ── Step 4: Seed test data ────────────────────────────────────────────────────
step 4 "Seeding DragonflyDB with test data"

if [[ "$SKIP_SEED" == true ]]; then
  warn "Skipped (--skip-seed)"
else
  PYTHONPATH="${SCHEMA_DIR}" "$VENV_PYTHON" seed_test_data.py --flush
  ok "Seed complete"
fi

# ── Step 5: Validate + Report ─────────────────────────────────────────────────
step 5 "Validate schema + generate report"

VALIDATE_FAILED=false
PYTHONPATH="${SCHEMA_DIR}" "$VENV_PYTHON" validate_schema.py || VALIDATE_FAILED=true
PYTHONPATH="${SCHEMA_DIR}" "$VENV_PYTHON" generate_test_report.py
ok "Report written to reports/"

echo ""
echo -e "${BOLD}══════════════════════════════════════════════════${RESET}"
if [[ "$VALIDATE_FAILED" == true ]]; then
  echo -e "${RED}  RESULT: FAILED — schema validation errors found${RESET}"
  echo -e "${BOLD}══════════════════════════════════════════════════${RESET}"
  exit 1
else
  echo -e "${GREEN}  RESULT: ALL STEPS PASSED${RESET}"
  echo -e "${BOLD}══════════════════════════════════════════════════${RESET}"
fi
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STEP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

DRAGONFLY_HOST="${DRAGONFLY_HOST:-127.0.0.1}"
DRAGONFLY_PORT="${DRAGONFLY_PORT:-6379}"

SKIP_SYNC=false
SKIP_SEED=false
USE_VENV=true

# ── parse args ────────────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case $1 in
    --skip-sync)  SKIP_SYNC=true;  shift ;;
    --skip-seed)  SKIP_SEED=true;  shift ;;
    --no-venv)    USE_VENV=false;  shift ;;
    -h|--help)
      grep '^#' "$0" | sed 's/^# \?//'
      exit 0 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

# ── helpers ───────────────────────────────────────────────────────────────────
BOLD="\033[1m"; GREEN="\033[32m"; RED="\033[31m"; YELLOW="\033[33m"; RESET="\033[0m"
step()  { echo -e "\n${BOLD}[${1}/${TOTAL_STEPS}] ${2}${RESET}"; }
ok()    { echo -e "  ${GREEN}✓${RESET}  $*"; }
fail()  { echo -e "  ${RED}✗${RESET}  $*"; }
warn()  { echo -e "  ${YELLOW}~${RESET}  $*"; }
TOTAL_STEPS=6

cd "${STEP_DIR}"

# ── Step 1: Prerequisites ─────────────────────────────────────────────────────
step 1 "Checking prerequisites"

if ! command -v python3 &>/dev/null && ! command -v python &>/dev/null; then
  fail "Python not found. Install Python 3.9+"
  exit 1
fi
PYTHON=$(command -v python3 2>/dev/null || command -v python)
PY_VER=$("$PYTHON" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
ok "Python ${PY_VER} at ${PYTHON}"

# Check DragonflyDB connectivity
if "$PYTHON" -c "
import socket, sys
try:
    s = socket.create_connection(('${DRAGONFLY_HOST}', ${DRAGONFLY_PORT}), timeout=3)
    s.close()
    sys.exit(0)
except Exception as e:
    print(f'Cannot reach DragonflyDB at ${DRAGONFLY_HOST}:${DRAGONFLY_PORT}: {e}')
    sys.exit(1)
"; then
  ok "DragonflyDB reachable at ${DRAGONFLY_HOST}:${DRAGONFLY_PORT}"
else
  fail "DragonflyDB not reachable. Start it first:"
  echo "      podman run -d --name dragonfly -p 6379:6379 --security-opt label=disable \\"
  echo "        docker.io/docker/dragonflydb/dragonfly:latest"
  exit 1
fi

# ── Step 2: Sync schema → service directories ─────────────────────────────────
step 2 "Syncing schema files → service directories"

if [[ "$SKIP_SYNC" == true ]]; then
  warn "Skipped (--skip-sync)"
else
  bash "${SCRIPT_DIR}/sync_schema.sh"
fi

# ── Step 3: Setup Python venv ─────────────────────────────────────────────────
step 3 "Setting up Python environment"

if [[ "$USE_VENV" == true ]]; then
  if [[ ! -f ".venv/bin/python" && ! -f ".venv/Scripts/python.exe" ]]; then
    "$PYTHON" -m venv .venv
    ok "Created .venv"
  else
    ok ".venv already exists"
  fi
  # Activate: Linux/macOS path; Windows (Git Bash) uses Scripts/
  if [[ -f ".venv/bin/python" ]]; then
    VENV_PYTHON=".venv/bin/python"
    VENV_PIP=".venv/bin/pip"
  else
    VENV_PYTHON=".venv/Scripts/python.exe"
    VENV_PIP=".venv/Scripts/pip.exe"
  fi
  "$VENV_PIP" install --quiet --upgrade pip
  "$VENV_PIP" install --quiet "redis>=4.6.0"
  ok "redis installed in .venv"
else
  VENV_PYTHON="$PYTHON"
  warn "Using system Python (--no-venv)"
fi

# ── Step 4: Seed test data ────────────────────────────────────────────────────
step 4 "Seeding DragonflyDB with test data"

if [[ "$SKIP_SEED" == true ]]; then
  warn "Skipped (--skip-seed)"
else
  "$VENV_PYTHON" seed_test_data.py --flush
  ok "Seed complete"
fi

# ── Step 5: Validate schema ───────────────────────────────────────────────────
step 5 "Validating schema"

if "$VENV_PYTHON" validate_schema.py; then
  ok "Validation passed"
else
  fail "Validation FAILED — see output above"
  VALIDATE_FAILED=true
fi

# ── Step 6: Generate test report ──────────────────────────────────────────────
step 6 "Generating test report"

"$VENV_PYTHON" generate_test_report.py
ok "Report written to reports/"

# ── Final summary ─────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}══════════════════════════════════════════════════${RESET}"
if [[ "${VALIDATE_FAILED:-false}" == true ]]; then
  echo -e "${RED}  RESULT: FAILED — schema validation errors found${RESET}"
  echo -e "${BOLD}══════════════════════════════════════════════════${RESET}"
  exit 1
else
  echo -e "${GREEN}  RESULT: ALL STEPS PASSED${RESET}"
  echo -e "${BOLD}══════════════════════════════════════════════════${RESET}"
fi
