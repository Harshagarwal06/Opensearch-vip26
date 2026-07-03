# =============================================================================
# DragonflyDB Schema Step — Makefile
# =============================================================================
# INDEPENDENT PROJECT — zero dependency on service source code.
# Schema lives here. Services DO NOT own dragonfly_schema.py.
#
# How schema reaches services:
#   Container (CI/CD):   Dockerfile COPY from schema/  (build from project root)
#   Local Python:        PYTHONPATH → schema/  (make env)
#   Kubernetes:          ConfigMap → pod volume mount  (make deploy-k8s)
#
# One-shot local:      make run
# CI before build:     export PYTHONPATH before each docker build (see make env)
# Kubernetes:          make deploy-k8s  [K8S_NS=your-namespace]
# =============================================================================

PYTHON      ?= python3
VENV        := .venv
VENV_PYTHON := $(VENV)/bin/python
VENV_PIP    := $(VENV)/bin/pip
K8S_NS      ?= default
SCHEMA_DIR  := $(shell pwd)/schema

ifeq ($(OS),Windows_NT)
  VENV_PYTHON := $(VENV)/Scripts/python.exe
  VENV_PIP    := $(VENV)/Scripts/pip.exe
endif

.PHONY: help env run setup seed validate report deploy-k8s deploy-k8s-dry clean

help:
	@echo ""
	@echo "  dragonfly_schema_step — independent schema project"
	@echo "  ─────────────────────────────────────────────────────────────────"
	@echo "  make env           Print PYTHONPATH export for local Python dev"
	@echo "  make run           Full local lifecycle (one command):"
	@echo "                       setup → seed → validate → report"
	@echo "  make setup         Create .venv + install redis"
	@echo "  make seed          Seed DragonflyDB with test data"
	@echo "  make validate      Validate key patterns, types, TTLs, fields"
	@echo "  make report        Generate timestamped JSON + text report"
	@echo "  make deploy-k8s    Push schema as K8s ConfigMap + patch Deployments"
	@echo "                       K8S_NS=$(K8S_NS)  override: make deploy-k8s K8S_NS=my-ns"
	@echo "  make clean         Remove .venv and reports/"
	@echo "  ─────────────────────────────────────────────────────────────────"
	@echo "  Schema folder: $(SCHEMA_DIR)"
	@echo ""

# ── local Python dev: print PYTHONPATH ───────────────────────────────────────
# Usage: eval $(make env)   OR   source scripts/sync_schema.sh --env
env:
	@echo "export PYTHONPATH=$(SCHEMA_DIR)$${PYTHONPATH:+:$$PYTHONPATH}"

# ── venv setup ───────────────────────────────────────────────────────────────
$(VENV_PYTHON):
	$(PYTHON) -m venv $(VENV)
	$(VENV_PIP) install --quiet --upgrade pip
	$(VENV_PIP) install --quiet "redis>=4.6.0"

setup: $(VENV_PYTHON)
	@echo "[setup] Virtual environment ready."

# ── seed ─────────────────────────────────────────────────────────────────────
seed: $(VENV_PYTHON)
	PYTHONPATH=$(SCHEMA_DIR) $(VENV_PYTHON) seed_test_data.py --flush

# ── validate ─────────────────────────────────────────────────────────────────
validate: $(VENV_PYTHON)
	PYTHONPATH=$(SCHEMA_DIR) $(VENV_PYTHON) validate_schema.py --verbose

# ── report ───────────────────────────────────────────────────────────────────
report: $(VENV_PYTHON)
	PYTHONPATH=$(SCHEMA_DIR) $(VENV_PYTHON) generate_test_report.py

# ── one-shot local run ────────────────────────────────────────────────────────
run:
	bash scripts/run_local.sh

# ── kubernetes deployment ─────────────────────────────────────────────────────
deploy-k8s:
	bash scripts/deploy_k8s.sh --namespace $(K8S_NS)

deploy-k8s-dry:
	bash scripts/deploy_k8s.sh --namespace $(K8S_NS) --dry-run

# ── clean ────────────────────────────────────────────────────────────────────
clean:
	rm -rf $(VENV) reports/
	@echo "[make] Cleaned."

PYTHON      ?= python3
VENV        := .venv
VENV_PYTHON := $(VENV)/bin/python
VENV_PIP    := $(VENV)/bin/pip
K8S_NS      ?= default

# Windows (Git Bash / WSL) may use Scripts/ instead of bin/
ifeq ($(OS),Windows_NT)
  VENV_PYTHON := $(VENV)/Scripts/python.exe
  VENV_PIP    := $(VENV)/Scripts/pip.exe
endif

.PHONY: help sync sync-dry run setup seed validate report deploy-k8s clean

help:
	@echo ""
	@echo "  dragonfly_schema_step — independent schema project"
	@echo "  ─────────────────────────────────────────────────────────────────"
	@echo "  make sync              Copy schema/  → service directories"
	@echo "  make sync-dry          Dry-run sync (shows what would change)"
	@echo "  make run               Full local lifecycle (one command)"
	@echo "                           sync → setup → seed → validate → report"
	@echo "  make setup             Create .venv + install redis"
	@echo "  make seed              Seed DragonflyDB with test data"
	@echo "  make validate          Validate key patterns, types, TTLs, fields"
	@echo "  make report            Generate timestamped JSON + text report"
	@echo "  make deploy-k8s        Push schema as K8s ConfigMap"
	@echo "                           K8S_NS=$(K8S_NS)  (override: make deploy-k8s K8S_NS=my-ns)"
	@echo "  make clean             Remove .venv and reports/"
	@echo "  ─────────────────────────────────────────────────────────────────"
	@echo ""

# ── sync schema → service directories ────────────────────────────────────────
sync:
	bash scripts/sync_schema.sh

sync-dry:
	bash scripts/sync_schema.sh --dry-run

# ── venv setup ───────────────────────────────────────────────────────────────
$(VENV_PYTHON):
	$(PYTHON) -m venv $(VENV)
	$(VENV_PIP) install --quiet --upgrade pip
	$(VENV_PIP) install --quiet "redis>=4.6.0"

setup: $(VENV_PYTHON)
	@echo "[setup] Virtual environment ready."

# ── seed ─────────────────────────────────────────────────────────────────────
seed: $(VENV_PYTHON)
	$(VENV_PYTHON) seed_test_data.py --flush

# ── validate ─────────────────────────────────────────────────────────────────
validate: $(VENV_PYTHON)
	$(VENV_PYTHON) validate_schema.py --verbose

# ── report ───────────────────────────────────────────────────────────────────
report: $(VENV_PYTHON)
	$(VENV_PYTHON) generate_test_report.py

# ── one-shot local run ────────────────────────────────────────────────────────
run:
	bash scripts/run_local.sh

# ── kubernetes deployment ─────────────────────────────────────────────────────
deploy-k8s:
	bash scripts/deploy_k8s.sh --namespace $(K8S_NS)

deploy-k8s-dry:
	bash scripts/deploy_k8s.sh --namespace $(K8S_NS) --dry-run

# ── clean ────────────────────────────────────────────────────────────────────
clean:
	rm -rf $(VENV) reports/
	@echo "[make] Cleaned."
