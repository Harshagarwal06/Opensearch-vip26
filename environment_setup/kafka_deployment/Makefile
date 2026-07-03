# ─────────────────────────────────────────────────────────────────────────────
# Kafka Avro Platform — local development Makefile  (WSL / Podman)
#
# Usage:
#   make local                  # full setup with Podman (default)
#   make local ENGINE=docker    # override to Docker if needed
#
#   make down                   # tear everything down
#
# Individual targets are also usable standalone (see below).
# ─────────────────────────────────────────────────────────────────────────────

ENGINE ?= podman

.PHONY: local validate compatibility up wait topics schemas smoke test down \
        help

# ── Single-command local setup ────────────────────────────────────────────────
# Runs: validate → compatibility → start stack → wait → create topics →
#       register V1 schemas → smoke test
local: validate compatibility up wait topics schemas smoke
	@echo ""
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo "  Local Kafka stack is READY  (engine: $(ENGINE))"
	@echo "  Kafka broker   : localhost:9092"
	@echo "  Schema Registry: http://localhost:8081"
	@echo "  Topics + V1 schemas registered. Smoke test passed."
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# ── Schema validation ─────────────────────────────────────────────────────────
validate:
	@echo "▶ Validating all .avsc schemas…"
	python scripts/validate_schemas.py

# ── Backward-compatibility check (v1 → v2) ───────────────────────────────────
compatibility:
	@echo "▶ Checking v1 → v2 backward compatibility…"
	python scripts/check_compatibility.py

# ── Run both schema checks (CI shortcut) ─────────────────────────────────────
test: validate compatibility

# ── Start the local Kafka + Schema Registry stack ────────────────────────────
up:
	@echo "▶ Starting stack ($(ENGINE))…"
	bash scripts/local/up.sh $(ENGINE)

# ── Block until Kafka and Schema Registry are healthy ────────────────────────
wait:
	@echo "▶ Waiting for Kafka and Schema Registry to be ready…"
	bash scripts/local/wait-for-stack.sh $(ENGINE)

# ── Create all topics (primary 6-partition + DLQ 3-partition) ────────────────
topics:
	@echo "▶ Creating topics…"
	bash scripts/local/create-test-topics.sh $(ENGINE)

# ── Register all V1 Avro schemas with Schema Registry ────────────────────────
schemas:
	@echo "▶ Registering V1 schemas…"
	bash scripts/local/register-test-schemas.sh

# ── Smoke test — produce one V1 CallTranscriptEvent ──────────────────────────
smoke:
	@echo "▶ Running smoke test…"
	bash scripts/local/smoke-test.sh $(ENGINE)

# ── Tear down containers and volumes ─────────────────────────────────────────
down:
	@echo "▶ Tearing down stack ($(ENGINE))…"
	bash scripts/local/down.sh $(ENGINE)

# ── Helm chart validation (CI) ───────────────────────────────────────────────
helm-lint:
	helm lint deploy/helm/kafka-avro-platform

helm-render:
	helm template kafka-avro-platform deploy/helm/kafka-avro-platform

# ── Help ─────────────────────────────────────────────────────────────────────
help:
	@echo "Targets (default engine: podman — WSL deployment):"
	@echo "  make local               Full setup: validate+start+wait+topics+schemas+smoke"
	@echo "  make local ENGINE=docker Override engine to Docker"
	@echo "  make validate            Validate all .avsc files"
	@echo "  make compatibility       Check v1→v2 backward compatibility"
	@echo "  make test                validate + compatibility (no engine needed)"
	@echo "  make up                  Start Podman Compose stack"
	@echo "  make wait                Wait for Kafka + Schema Registry"
	@echo "  make topics              Create all Kafka topics"
	@echo "  make schemas             Register V1 schemas with Schema Registry"
	@echo "  make smoke               Produce one test V1 message"
	@echo "  make down                Tear down stack + volumes"
	@echo "  make helm-lint           Lint Helm chart"
