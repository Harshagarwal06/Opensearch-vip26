# DragonflyDB Schema Step — Execution Guide

## Purpose

This guide walks you through the full validation lifecycle for the DragonflyDB
schema: start DragonflyDB → seed test data → validate key structure → generate
a test report.

---

## Prerequisites

### 1. DragonflyDB running

**Option A — Podman (WSL/local)**
```bash
podman run -d \
  --name dragonfly \
  -p 6379:6379 \
  --security-opt label=disable \
  docker.io/docker/dragonflydb/dragonfly:latest
```

**Option B — via podman-compose (full stack)**
```bash
cd /path/to/Opensearch-vip26
podman-compose -f podman-compose.yaml up -d dragonfly
```

Verify DragonflyDB is up:
```bash
redis-cli -h 127.0.0.1 -p 6379 PING
# Expected: PONG
```

### 2. Python environment

```bash
cd environment_setup/dragonfly_deployment
python -m venv .venv
source .venv/bin/activate          # Windows WSL: same command
pip install redis>=4.6.0
```

### 3. Environment variables

Copy `.env.example` and set values:
```bash
cp .env.example .env
```

| Variable | Default | Description |
|----------|---------|-------------|
| `DRAGONFLY_HOST` | `127.0.0.1` | DragonflyDB host |
| `DRAGONFLY_PORT` | `6379` | DragonflyDB port |
| `DRAGONFLY_PASSWORD` | *(empty)* | Password if AUTH enabled |
| `DRAGONFLY_DB` | `0` | DB index |
| `TEST_TENANT_A` | `tenantA` | Primary test tenant |
| `TEST_TENANT_B` | `tenantB` | Secondary tenant for isolation check |
| `REPORT_OUTPUT_DIR` | `./reports` | Where to write JSON/text reports |

---

## Execution Steps

### Step 1 — Seed test data

Seeds all key patterns for two tenants into DragonflyDB. Safe to re-run; each
key is written with `SET` / `HSET` so data is idempotent.

```bash
python seed_test_data.py
```

Expected output:
```
[seed] Connecting to 127.0.0.1:6379 …
[seed] Flushing test keys for tenantA, tenantB …
[seed] Seeding GLOBAL keys …
[seed] Seeding SEG keys for tenantA …
[seed] Seeding SEG keys for tenantB …
… (all 9 namespaces) …
[seed] Done — seeded 142 keys (71 per tenant).
```

### Step 2 — Validate schema

Connects to DragonflyDB and checks every expected key:
- key exists
- Redis type matches schema (STRING / HASH / SET / ZSET / LIST)
- TTL is set (unless intentionally immortal)
- HASH keys contain all required fields

```bash
python validate_schema.py
```

Expected output:
```
[validate] Checking 142 keys across 2 tenants …

  GLOBAL     ........ 6/6  PASS
  SEG        ........ 9/9  PASS
  ML         ........ 8/8  PASS
  FS         ........ 8/8  PASS
  INTEL      ........ 8/8  PASS
  LLM        ........ 9/9  PASS
  GW         ........ 9/9  PASS
  MON        ........ 9/9  PASS
  TRACE      ........ 8/8  PASS

[validate] Result: 142/142 PASS  (0 failures)
```

A non-zero exit code is returned if any checks fail.

### Step 3 — Generate test report

Runs all validations and writes a structured report to `./reports/`.

```bash
python generate_test_report.py
```

Expected output:
```
[report] Running full schema validation …
[report] Writing reports/dragonfly_schema_report_20240115_143022.json …
[report] Writing reports/dragonfly_schema_report_20240115_143022.txt  …
[report] ── SUMMARY ──────────────────────────────────────────
[report]   Total keys checked : 142
[report]   Passed             : 142
[report]   Failed             : 0
[report]   Coverage           : 100.0%
[report]   Tenant isolation   : PASS (tenantA keys not visible to tenantB)
[report]   TTL compliance     : PASS (all transient keys have TTL set)
[report] ─────────────────────────────────────────────────────
```

---

## Single Command (all three steps)

```bash
python seed_test_data.py && python validate_schema.py && python generate_test_report.py
```

Or use the Makefile shortcut:
```bash
make validate-schema
```

---

## Validation Checks Per Namespace

### Global
- `global:tenants` → SET, contains `tenantA`, `tenantB`
- `global:tenant:tenantA:config` → HASH with fields: plan, max_calls_per_day, region
- `global:schema_version` → STRING equals `v1`

### Segmentation (`seg`)
- `tenantA:seg:centroids:v1` → STRING, TTL ≤ 600s
- `tenantA:seg:call:test-call-001:status` → STRING, TTL ≤ 86400s
- `tenantA:seg:call:test-call-001:segments` → STRING (JSON), TTL ≤ 7200s
- `tenantA:seg:call:test-call-001:lock` → STRING, TTL ≤ 30s

### ML (`ml`)
- `tenantA:ml:centroids:v1` → STRING, TTL ≤ 600s
- `tenantA:ml:embed:{hash}` → STRING, TTL ≤ 3600s
- `tenantA:ml:model:sentiment:meta` → HASH with: model_name, version, loaded_at

### Feature Store (`fs`)
- `tenantA:fs:centroids:v1` → STRING, TTL ≤ 600s
- `tenantA:fs:agent:agent-001:features` → HASH with: avg_sentiment, call_count, top_intent
- `tenantA:fs:model:cluster:v1` → STRING

### Intelligence (`intel`)
- `tenantA:intel:label:{hash}` → HASH with: label, score, path, created_at
- `tenantA:intel:call:test-call-001:result` → HASH with: label, path, latency_ms
- `tenantA:intel:cb:llm-service:state` → HASH with: state, fail_count

### LLM (`llm`)
- `tenantA:llm:result:{hash}` → HASH with: label, confidence, tokens_used, model
- `tenantA:llm:rate:openai:rpm` → STRING, TTL ≤ 60s
- `tenantA:llm:cb:openai:state` → HASH with: state, fail_count, last_fail_ts

### API Gateway (`gw`)
- `tenantA:gw:session:{hash}` → HASH with: user_id, tenant, expires_at
- `tenantA:gw:rl:ip:127.0.0.1:1min` → STRING, TTL ≤ 60s
- `tenantA:gw:cb:intelligence-service:state` → HASH with: state

### Monitoring (`mon`)
- `tenantA:mon:drift:cluster:run-001` → HASH with: status, ks_statistic, p_value
- `tenantA:mon:alert:alert-001` → HASH with: severity, message, fired_at
- `tenantA:mon:health:segmentation-service` → HASH with: status, last_seen_at

### Job Tracing (`trace`)
- `tenantA:trace:call:test-call-001:pipeline` → STRING (JSON), TTL ≤ 604800s
- `tenantA:trace:call:test-call-001:steps` → ZSET, ≥ 1 member
- `tenantA:trace:call:test-call-001:step:ingested` → HASH with: service, status, started_at, ended_at, duration_ms
- `tenantA:trace:active` → SET
- `tenantA:trace:completed` → ZSET

---

## Tenant Isolation Check

The isolation check verifies that querying under tenantA's namespace does not
return keys seeded under tenantB, and vice versa:

```python
# Collect all keys for tenantA
keys_a = set(r.scan_iter("tenantA:*"))
keys_b = set(r.scan_iter("tenantB:*"))
assert keys_a.isdisjoint(keys_b), "Tenant isolation violation!"
```

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|-------------|-----|
| `ConnectionRefusedError` | DragonflyDB not running | `podman start dragonfly` |
| Key missing after seed | Seed script errored mid-run | Check seed output, re-run |
| TTL check failing | Key written without `ex=` | Check service code uses `TTL.*` constants |
| Type mismatch | Old data from previous run | Run `FLUSHDB` on test DB then re-seed |
| Hash missing field | Schema changed | Update expected fields in `validate_schema.py` |
