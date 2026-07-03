# DragonflyDB Schema — Full Reference Guide

## 1. Overview

This document describes the production-grade DragonflyDB (Redis-compatible)
key schema used across all eight services of the Call Intelligence Platform.

DragonflyDB is a Redis-compatible in-memory data store with higher throughput
and lower memory overhead than Redis OSS. All Redis commands, data types, and
client libraries work without modification.

### Architecture position

```
┌─────────────────────────────────────────────────────────────────┐
│                    Call Intelligence Platform                    │
│                                                                  │
│  ingestion ─► segmentation ─► realtime-ml ─► intelligence       │
│       │            │               │               │             │
│       └────────────┴───────────────┴───────────────┘            │
│                            │                                     │
│                      DragonflyDB :6379                           │
│                    (single-node or cluster)                      │
│                                                                  │
│  ┌──────────┐  ┌────────────┐  ┌─────────────┐                  │
│  │feature-  │  │intelligence│  │  api-gateway │                  │
│  │  store   │  │  -service  │  │             │                  │
│  └──────────┘  └────────────┘  └─────────────┘                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. Design Principles

| # | Principle | Detail |
|---|-----------|--------|
| 1 | **Namespaced keys** | `{tenant}:{service}:{entity}:{id}` — tenant is always first segment |
| 2 | **Every key has a TTL** | No immortal keys except `global:*` admin config |
| 3 | **Right data type** | Hash for records, ZSET for timeseries, SET for membership, String for atomic counters |
| 4 | **Atomic operations** | `SET NX PX` for locks, `INCR` for counters — never `GET→SET` |
| 5 | **Multi-tenant isolation** | Two tenants never share a key prefix |
| 6 | **Schema version in key** | e.g. `centroids:v1` — allows rolling migration without downtime |
| 7 | **SHA-256 hashing for long values** | Text/token content uses `sha256[:16]` to keep keys bounded |

---

## 3. Namespace Map

| Prefix | Service | Owns |
|--------|---------|------|
| `seg` | segmentation-service | centroids, call status, processing locks |
| `ml` | realtime-ml-service | embedding cache, model metadata, cluster stats |
| `fs` | feature-store | centroids (canonical), agent features, model artifacts |
| `intel` | intelligence-service | label cache, similarity results, routing counters, CB state |
| `llm` | llm-service | LLM result cache, batch status, provider rate limits |
| `gw` | api-gateway | sessions, rate limiting, request dedup, response cache |
| `mon` | monitoring-service | drift runs, alerts, metric timeseries, health heartbeats |
| `trace` | cross-service | end-to-end job tracing per call through the pipeline |
| `global` | platform admin | tenant registry, per-tenant config, global locks |

---

## 4. Key Catalogue

### 4.1 Global

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `global:tenants` | SET | none | All registered tenant IDs |
| `global:tenant:{t}:config` | HASH | none | Tenant config (plan, limits, providers) |
| `global:tenant:{t}:quota` | HASH | none | Daily quota counters |
| `global:lock:{resource}` | STRING | 120s | Cross-service distributed lock |
| `global:schema_version` | STRING | none | Deployed schema version string |
| `global:feature_refresh:lock` | STRING | 120s | Guards concurrent centroid refresh |

### 4.2 segmentation-service (`seg`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:seg:centroids:v1` | STRING | 600s | Cluster centroid matrix (JSON) |
| `{t}:seg:call:{id}:status` | STRING | 24h | Call status string |
| `{t}:seg:call:{id}:segments` | STRING | 2h | Enriched segments (JSON) |
| `{t}:seg:call:{id}:lock` | STRING | 30s | Dedup processing lock |
| `{t}:seg:metrics:processed:total` | STRING | none | Monotonic counter |
| `{t}:seg:metrics:errors:total` | STRING | none | Monotonic counter |
| `{t}:seg:metrics:latency:p99` | STRING | 3d | P99 latency ms |
| `{t}:seg:dlq:call_ids` | SET | none | DLQ membership |
| `{t}:seg:window_config` | HASH | none | Runtime config overrides |

### 4.3 realtime-ml-service (`ml`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:ml:centroids:v1` | STRING | 600s | Centroid copy for ML service |
| `{t}:ml:embed:{hash}` | STRING | 1h | Embedding vector cache |
| `{t}:ml:model:sentiment:meta` | HASH | none | Loaded model metadata |
| `{t}:ml:model:cluster:meta` | HASH | none | K-means model metadata |
| `{t}:ml:cluster:{id}:stats` | HASH | 1h | Per-cluster rolling stats |
| `{t}:ml:rate:rpm` | STRING | 60s | Requests-per-minute counter |
| `{t}:ml:metrics:embed_errors` | STRING | none | Error counter |
| `{t}:ml:metrics:cluster_assignments` | HASH | 3d | cluster_id → count |

### 4.4 feature-store (`fs`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:fs:centroids:v1` | STRING | 600s | **Canonical** centroid store |
| `{t}:fs:agent:{id}:features` | HASH | 24h | Per-agent aggregated features |
| `{t}:fs:topic:dist` | HASH | 1h | Topic → call count distribution |
| `{t}:fs:intent:dist` | HASH | 1h | Intent → call count distribution |
| `{t}:fs:model:{name}:{ver}` | STRING | none | Model artifact reference |
| `{t}:fs:ttl_index` | ZSET | none | Expiry index for background sweeper |
| `{t}:fs:write_lock:{key}` | STRING | 30s | Write-side distributed lock |
| `{t}:fs:shard:health` | HASH | 30s | Shard health state |

### 4.5 intelligence-service (`intel`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:intel:label:{hash}` | HASH | 12h | Cached classification result |
| `{t}:intel:similarity:{call_id}` | STRING | 2h | Top-k similarity results |
| `{t}:intel:llm_queue` | LIST | none | FIFO LLM escalation buffer |
| `{t}:intel:path:{path}:count` | STRING | 60s | Routing path rate counter |
| `{t}:intel:thresholds` | HASH | none | Runtime threshold overrides |
| `{t}:intel:call:{id}:result` | HASH | 12h | Final routing result |
| `{t}:intel:metrics:path_counts` | HASH | 3d | path → total count |
| `{t}:intel:cb:{service}:state` | HASH | 5min | Circuit-breaker state |

### 4.6 llm-service (`llm`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:llm:result:{hash}` | HASH | 24h | Cached LLM inference result |
| `{t}:llm:batch:{id}:status` | HASH | 24h | Batch processing state |
| `{t}:llm:rate:{provider}:rpm` | STRING | 60s | RPM counter per provider |
| `{t}:llm:rate:{provider}:tpm` | STRING | 60s | TPM counter per provider |
| `{t}:llm:prompt:{hash}` | STRING | 24h | Rendered prompt cache |
| `{t}:llm:metrics:total_tokens` | STRING | none | Total token counter |
| `{t}:llm:metrics:total_calls` | STRING | none | Total call counter |
| `{t}:llm:metrics:errors` | STRING | none | Error counter |
| `{t}:llm:cb:{provider}:state` | HASH | 5min | Provider circuit-breaker |

### 4.7 api-gateway (`gw`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:gw:session:{hash}` | HASH | 1h | Authenticated session |
| `{t}:gw:rl:ip:{ip}:{window}` | STRING | 60s | IP rate limit counter |
| `{t}:gw:rl:user:{id}:{window}` | STRING | 60s | User rate limit counter |
| `{t}:gw:dedup:{hash}` | STRING | 5s | Request idempotency key |
| `{t}:gw:cache:{hash}` | STRING | 2h | Response cache |
| `{t}:gw:cb:{service}:state` | HASH | 5min | Circuit-breaker state |
| `{t}:gw:metrics:req:total` | STRING | none | Total request counter |
| `{t}:gw:metrics:req:{code}` | STRING | none | Counter by HTTP status |
| `{t}:gw:metrics:latency:p99` | STRING | 3d | P99 latency ms |

### 4.8 monitoring-service (`mon`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:mon:drift:{model}:{run_id}` | HASH | 7d | Drift run result |
| `{t}:mon:drift:{model}:latest_run_id` | STRING | 7d | Latest run pointer |
| `{t}:mon:alert:{id}` | HASH | 30d | Alert record |
| `{t}:mon:alerts:active` | SET | none | Firing alert IDs |
| `{t}:mon:alerts:suppressed` | SET | 30d | Suppressed alert IDs |
| `{t}:mon:ts:{metric}` | ZSET | 3d | Metric timeseries samples |
| `{t}:mon:health:{service}` | HASH | 30s | Service health heartbeat |
| `{t}:mon:health:dead_services` | SET | none | Services missing heartbeat |
| `{t}:mon:retrain:{model}:trigger` | STRING | 7d | Retraining trigger flag |

### 4.9 Job Tracing (`trace`)

| Key | Type | TTL | Description |
|-----|------|-----|-------------|
| `{t}:trace:call:{id}:pipeline` | STRING | 7d | Full pipeline summary (JSON) |
| `{t}:trace:call:{id}:steps` | ZSET | 7d | Step names scored by epoch_ms |
| `{t}:trace:call:{id}:step:{step}` | HASH | 7d | Per-step execution detail |
| `{t}:trace:active` | SET | 24h | In-flight call IDs |
| `{t}:trace:completed` | ZSET | 30d | Completed call IDs by epoch_ms |
| `{t}:trace:failed` | ZSET | 30d | Failed call IDs by epoch_ms |
| `{t}:trace:stats:step:{step}:latency` | ZSET | 3d | Latency samples per step |
| `{t}:trace:stats:pipeline:latency` | ZSET | 3d | End-to-end latency samples |

---

## 5. Job Tracing Pipeline

### 5.1 Pipeline stages

```
call_id →  ingested  →  segmented  →  ml_enriched  →  intel_routed
                                                              │
                                              ┌───────────────┴────────────────┐
                                        path≠llm                          path=llm
                                              │                                │
                                           indexed                       llm_labeled
                                                                               │
                                                                           indexed
```

### 5.2 Step HASH fields

| Field | Type | Description |
|-------|------|-------------|
| `service` | string | Service that executed this step |
| `status` | string | `pending` \| `running` \| `ok` \| `failed` \| `skipped` |
| `started_at` | ISO-8601 | When the step began |
| `ended_at` | ISO-8601 | When the step ended (empty while running) |
| `duration_ms` | integer | Wall-clock ms |
| `error` | string | Error message if `status=failed` |
| `meta` | JSON string | Step-specific: `{"cluster_id":2,"path":"cluster"}` |

### 5.3 Write sequence per service

```python
import time, json
from datetime import datetime, timezone

k    = Keys("tenantA")
now  = lambda: datetime.now(timezone.utc).isoformat()
ms   = lambda: int(time.time() * 1000)

# ── on step START ──────────────────────────────────────────────
r.hset(k.trace.step_detail(call_id, "segmented"), mapping={
    "service":    "segmentation-service",
    "status":     "running",
    "started_at": now(),
    "ended_at":   "",
    "duration_ms": 0,
    "error":      "",
    "meta":       "{}",
})
r.zadd(k.trace.steps_timeline(call_id), {f"segmented": ms()})
r.sadd(k.trace.active_jobs(), call_id)
r.expire(k.trace.step_detail(call_id, "segmented"), TTL.TRACE_STEP)

# ── on step END ────────────────────────────────────────────────
duration = ms() - start_ms
r.hset(k.trace.step_detail(call_id, "segmented"), mapping={
    "status":     "ok",
    "ended_at":   now(),
    "duration_ms": duration,
    "meta":       json.dumps({"segments": 4}),
})
r.zadd(k.trace.step_latency_samples("segmented"), {call_id: duration})

# ── on COMPLETION (last step = indexed) ───────────────────────
r.zadd(k.trace.completed_jobs(), {call_id: ms()})
r.srem(k.trace.active_jobs(), call_id)
r.set(k.trace.pipeline_summary(call_id), json.dumps({
    "call_id": call_id, "tenant": "tenantA",
    "status": "completed", "path": "cluster",
    "total_duration_ms": 850,
    "started_at": "…", "completed_at": "…",
}), ex=TTL.TRACE_JOB)
```

---

## 6. Multi-Tenant Isolation

All keys are prefixed with the tenant ID. To read all keys for a tenant:

```bash
# Never use KEYS in production — use SCAN with MATCH
redis-cli --scan --pattern "tenantA:*"
```

To enforce isolation at the application layer:

```python
k = Keys(tenant_id_from_jwt)   # tenant comes from the auth token
r.get(k.seg.centroids())       # can only access tenantA keys
```

---

## 7. Circuit Breaker Pattern

The circuit-breaker HASH is used by `api-gateway` and `intelligence-service`
to protect downstream service calls:

```
CLOSED ──(fail_count >= threshold)──► OPEN ──(timeout elapsed)──► HALF-OPEN
  ▲                                                                    │
  └──────────────────────(probe succeeds)─────────────────────────────┘
```

HASH fields: `state`, `fail_count`, `last_fail_ts`, `open_since`, `half_open_probes`

---

## 8. Rate Limiting

Per-IP and per-user rate limiting uses atomic INCR + EXPIRE:

```python
key   = k.gw.rate_limit_ip(client_ip)
count = r.incr(key)
if count == 1:
    r.expire(key, TTL.RATE_WINDOW)   # only set TTL on first increment
if count > LIMIT:
    raise TooManyRequestsError
```

---

## 9. TTL Reference

| Constant | Seconds | Use |
|----------|---------|-----|
| `LOCK_DEFAULT` | 30 | Short distributed lock |
| `LOCK_LONG` | 120 | Long job lock |
| `CENTROIDS` | 600 | ML centroid matrix |
| `EMBEDDING_CACHE` | 3,600 | Per-text embedding |
| `SESSION` | 3,600 | API session |
| `RATE_WINDOW` | 60 | Rate-limit window |
| `REQUEST_DEDUP` | 5 | Idempotency window |
| `CALL_STATUS` | 86,400 | Call processing status |
| `LABEL_CACHE` | 43,200 | Intel label cache |
| `LLM_RESULT_CACHE` | 86,400 | LLM result |
| `CIRCUIT_BREAKER` | 300 | CB open state |
| `HEALTH_HEARTBEAT` | 30 | Liveness heartbeat |
| `TRACE_JOB` | 604,800 | Full pipeline trace |
| `DRIFT_RUN` | 604,800 | Drift run result |
| `ALERT_STATE` | 2,592,000 | Alert history |
| `METRIC_SAMPLE` | 259,200 | Metric sample window |
