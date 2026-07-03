"""
seed_test_data.py
─────────────────
Seeds DragonflyDB with representative data for ALL key patterns defined in
dragonfly_schema.py.  Covers two tenants (tenantA, tenantB) so that multi-
tenant isolation can be verified.

Usage:
    python seed_test_data.py [--flush]

Options:
    --flush   Delete ALL keys matching tenantA:* and tenantB:* before seeding.
              Useful for a clean-slate re-run.  Does NOT flush the whole DB.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import redis

# ─── path so dragonfly_schema can be imported directly ───────────────────────
_ROOT = Path(__file__).resolve().parents[3]          # repo root
sys.path.insert(0, str(_ROOT / "environment_setup" / "dragonfly_deployment" / "schema"))

from dragonfly_schema import Keys, TTL, PIPELINE_STEPS  # noqa: E402


# ─── helpers ─────────────────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ms() -> int:
    return int(time.time() * 1000)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def _load_env() -> None:
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())


# ─── connect ─────────────────────────────────────────────────────────────────

def connect() -> redis.Redis:
    _load_env()
    host = _env("DRAGONFLY_HOST", "127.0.0.1")
    port = int(_env("DRAGONFLY_PORT", "6379"))
    password = _env("DRAGONFLY_PASSWORD") or None
    db = int(_env("DRAGONFLY_DB", "0"))
    print(f"[seed] Connecting to {host}:{port} db={db} …")
    r = redis.Redis(host=host, port=port, password=password, db=db,
                    decode_responses=True, socket_connect_timeout=5)
    r.ping()
    print("[seed] Connection OK.")
    return r


# ─── flush helpers ───────────────────────────────────────────────────────────

def flush_tenant_keys(r: redis.Redis, tenant: str) -> int:
    keys = list(r.scan_iter(f"{tenant}:*"))
    if keys:
        r.delete(*keys)
    return len(keys)


# ─── seeders per namespace ────────────────────────────────────────────────────

def get_real_centroids():
    """Returns real semantic centroids using the embedding model."""
    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np
        model = SentenceTransformer('all-MiniLM-L6-v2')
        
        cluster_phrases = [
            # 0: technical issue
            ['software error crash broken connection', 'internet down router disconnecting', 'application hanging freezing error code'],
            # 1: billing issue
            ['charged twice refund money back overcharged', 'payment error invoice incorrect', 'billing dispute high charges hidden fees'],
            # 2: account
            ['password reset login access locked out', 'update profile email credentials', 'unauthorized access account security'],
            # 3: information request
            ['how does it work pricing plans features', 'warranty coverage terms and conditions', 'product specifications manual documentation'],
            # 4: service_request
            ['schedule technician repair equipment dispatch', 'book appointment maintenance status', 'install equipment setup help'],
            # 5: escalation
            ['speak to manager immediately unacceptable', 'higher up supervisor formal complaint', 'terrible service angry unhappy frustrated cancel'],
            # 6: sales
            ['interested in buying purchasing new subscription', 'upgrade plan discount offers promotional pricing']
        ]
        
        centroids = []
        for phrases in cluster_phrases:
            vecs = model.encode(phrases)
            centroid = np.mean(vecs, axis=0)
            centroid = centroid / np.linalg.norm(centroid)
            centroids.append(centroid.tolist())
        return json.dumps(centroids)
    except Exception as e:
        print(f"[seed] Warning: Could not generate real centroids ({e}). Using mock 384-dim.")
        import numpy as np
        rng = np.random.default_rng(seed=42)
        centroids = []
        for i in range(6):
            vec = rng.standard_normal(384)
            vec = vec / np.linalg.norm(vec)
            centroids.append(vec.tolist())
        return json.dumps(centroids)


def seed_global(r: redis.Redis, tenants: list[str]) -> int:
    count = 0
    k = Keys.global_()

    # tenant SET
    r.delete("global:tenants")
    r.sadd("global:tenants", *tenants)
    count += 1

    for t in tenants:
        # per-tenant config
        r.hset(f"global:tenant:{t}:config", mapping={
            "plan": "enterprise",
            "max_calls_per_day": "10000",
            "region": "us-east-1",
            "opensearch_index": f"calls-{t}",
        })
        # per-tenant quota
        r.hset(f"global:tenant:{t}:quota", mapping={
            "calls_today": "0",
            "tokens_today": "0",
            "last_reset": _now(),
        })
        count += 2

    r.set("global:schema_version", "v1")
    count += 1
    return count


def seed_seg(r: redis.Redis, k: Keys, call_id: str) -> int:
    count = 0
    centroids = get_real_centroids()

    r.set(k.seg.centroids(), centroids, ex=TTL.CENTROIDS)
    r.set(k.seg.call_status(call_id), "completed", ex=TTL.CALL_STATUS)
    r.set(k.seg.call_segments(call_id),
          json.dumps([{"text": "Hello", "start_s": 0.0, "end_s": 2.5, "speaker": "AGENT"}]),
          ex=TTL.CALL_SEGMENTS)
    r.set(k.seg.processing_lock(call_id), "1", ex=TTL.LOCK_DEFAULT)
    r.incr(k.seg.metric_counter("processed:total"))
    r.incr(k.seg.metric_counter("errors:total"))
    r.set(k.seg.metric_latency_p99(), "45", ex=TTL.METRIC_SAMPLE)
    r.sadd(k.seg.dlq_set(), "dead-call-999")
    r.hset(k.seg.window_config(), mapping={
        "segment_min_words": "3",
        "max_speakers": "10",
    })
    return 9


def seed_ml(r: redis.Redis, k: Keys, call_id: str) -> int:
    import numpy as np

    text_hash = _sha("Hello, how can I help you today?")

    # Use REAL semantic centroids for consistency
    centroids_json = get_real_centroids()

    r.set(k.ml.centroids(), centroids_json, ex=TTL.CENTROIDS)
    # Also write to seg namespace for segmentation-service compatibility
    r.set(k.seg.centroids(), centroids_json, ex=TTL.CENTROIDS)

    # Cache a sample embedding (384-dim)
    EMBEDDING_DIM = 384
    rng = np.random.default_rng(seed=42)
    sample_embed = rng.standard_normal(EMBEDDING_DIM).tolist()
    r.set(k.ml.embedding_cache(text_hash),
          json.dumps(sample_embed), ex=TTL.EMBEDDING_CACHE)
    r.hset(k.ml.model_meta("sentiment"), mapping={
        "model_name": "distilbert-base-uncased",
        "version": "1.0.0",
        "loaded_at": _now(),
        "device": "cpu",
    })
    r.hset(k.ml.model_meta("cluster"), mapping={
        "model_name": "all-MiniLM-L6-v2",
        "version": "1.0.0",
        "loaded_at": _now(),
        "k": "6",
        "dimension": "384",
    })
    r.hset(k.ml.cluster_stats("2"), mapping={
        "call_count": "142",
        "avg_sentiment": "0.72",
        "top_intent": "billing issue",
        "updated_at": _now(),
    })
    r.set(k.ml.rate_counter("rpm"), "0", ex=TTL.RATE_WINDOW)
    r.incr(k.ml.metric_counter("embed_errors"))
    r.hset(k.ml.cluster_assignments(), mapping={"0": "45", "1": "38", "2": "59"})
    return 8


def seed_fs(r: redis.Redis, k: Keys, agent_id: str = "agent-001") -> int:
    # Use REAL semantic centroids for consistency
    centroids_json = get_real_centroids()

    # Write centroids to ALL key namespaces so every service can find them:
    # 1. seg namespace (used by segmentation-service/consumer.py)
    r.set(k.seg.centroids(), centroids_json, ex=TTL.CENTROIDS)
    # 2. ml namespace (used by realtime-ml-service/app.py)
    r.set(k.ml.centroids(), centroids_json, ex=TTL.CENTROIDS)
    # 3. fs namespace (feature-store canonical location)
    r.set(k.fs.centroids(), centroids_json, ex=TTL.CENTROIDS)

    # Also store cluster label metadata
    cluster_labels = {
        "0": "technical issue",
        "1": "billing issue",
        "2": "account",
        "3": "information request",
        "4": "service_request",
        "5": "escalation",
    }
    r.hset(f"{k.tenant}:cluster:labels", mapping=cluster_labels)

    r.hset(k.fs.agent_features(agent_id), mapping={
        "avg_sentiment": "0.68",
        "call_count": "234",
        "top_intent": "billing issue",
        "avg_duration_s": "185",
        "updated_at": _now(),
    })
    r.hset(k.fs.topic_distribution(), mapping={
        "billing": "120", "technical": "80", "complaints": "34",
    })
    r.hset(k.fs.intent_distribution(), mapping={
        "billing_query": "110", "cancel_service": "44", "tech_support": "80",
    })
    r.set(k.fs.model_artifact("cluster", "v1"), "models/cluster_v1.pkl")
    r.zadd(k.fs.ttl_index(), {"tenantA:fs:agent:agent-001:features": _ms() + TTL.AGENT_FEATURES * 1000})
    r.set(k.fs.write_lock("centroids"), "1", ex=TTL.LOCK_DEFAULT)
    r.hset(k.fs.shard_health(), mapping={"status": "healthy", "last_seen": _now()})
    return 8


def seed_intel(r: redis.Redis, k: Keys, call_id: str) -> int:
    text_hash = _sha("billing issue")

    r.hset(k.intel.label_cache(text_hash), mapping={
        "label": "billing issue",
        "score": "0.94",
        "path": "cluster",
        "created_at": _now(),
    })
    r.expire(k.intel.label_cache(text_hash), TTL.LABEL_CACHE)
    r.set(k.intel.similarity_result(call_id),
          json.dumps([{"call_id": "ref-001", "score": 0.91}]),
           ex=TTL.SIMILARITY_RESULT)
    r.rpush(k.intel.llm_queue(), json.dumps({"call_id": call_id, "text": "I want to cancel"}))
    r.incr(k.intel.path_rate_counter("cluster"))
    r.incr(k.intel.path_rate_counter("llm"))
    r.hset(k.intel.thresholds(), mapping={
        "similarity_min": "0.85", "cluster_confidence": "0.70",
    })
    r.hset(k.intel.call_result(call_id), mapping={
        "label": "billing issue",
        "path": "cluster",
        "latency_ms": "12",
        "decided_at": _now(),
    })
    r.hset(k.intel.circuit_breaker("llm-service"), mapping={
        "state": "closed", "fail_count": "0",
        "last_fail_ts": "", "open_since": "",
    })
    return 8


def seed_llm(r: redis.Redis, k: Keys) -> int:
    text_hash = _sha("I want to cancel my subscription please help")

    r.hset(k.llm.result_cache(text_hash), mapping={
        "label": "cancel_service",
        "confidence": "0.97",
        "tokens_used": "412",
        "model": "gpt-4o-mini",
        "inferred_at": _now(),
    })
    r.expire(k.llm.result_cache(text_hash), TTL.LLM_RESULT_CACHE)
    r.hset(k.llm.batch_status("batch-001"), mapping={
        "status": "completed",
        "total": "50",
        "processed": "50",
        "started_at": _now(),
    })
    r.set(k.llm.rate_counter("openai", "rpm"), "3", ex=TTL.RATE_WINDOW)
    r.set(k.llm.rate_counter("openai", "tpm"), "1200", ex=TTL.RATE_WINDOW)
    prompt_hash = _sha("You are an expert call center analyst…")
    r.set(k.llm.prompt_cache(prompt_hash), "You are an expert…", ex=TTL.LLM_RESULT_CACHE)
    r.incr(k.llm.metric_counter("total_tokens"))
    r.incr(k.llm.metric_counter("total_calls"))
    r.incr(k.llm.metric_counter("errors"))
    r.hset(k.llm.circuit_breaker("openai"), mapping={
        "state": "closed", "fail_count": "0", "last_fail_ts": "",
    })
    return 9


def seed_gw(r: redis.Redis, k: Keys) -> int:
    token_hash = _sha("eyJhbGciOiJIUzI1NiJ9.test")
    req_hash   = _sha("GET /api/v1/calls 127.0.0.1")
    ep_hash    = _sha("/api/v1/status")

    r.hset(k.gw.session(token_hash), mapping={
        "user_id": "user-42",
        "tenant": k.tenant,
        "roles": "analyst",
        "expires_at": _now(),
    })
    r.expire(k.gw.session(token_hash), TTL.SESSION)
    r.set(k.gw.rate_limit_ip("127.0.0.1"), "1", ex=TTL.RATE_WINDOW)
    r.set(k.gw.rate_limit_user("user-42"), "1", ex=TTL.RATE_WINDOW)
    r.set(k.gw.request_dedup(req_hash), "1", ex=TTL.REQUEST_DEDUP)
    # Using EMBEDDING_CACHE as a fallback for results
    r.set(k.gw.response_cache(ep_hash), json.dumps({"status": "ok"}), ex=TTL.EMBEDDING_CACHE)
    r.hset(k.gw.circuit_breaker("intelligence-service"), mapping={
        "state": "closed", "fail_count": "0",
    })
    r.incr(k.gw.metric_counter("req:total"))
    r.incr(k.gw.metric_counter("req:200"))
    r.set(k.gw.metric_latency_p99(), "28", ex=TTL.METRIC_SAMPLE)
    return 9


def seed_mon(r: redis.Redis, k: Keys) -> int:
    r.hset(k.mon.drift_run("cluster", "run-001"), mapping={
        "status": "passed",
        "ks_statistic": "0.04",
        "p_value": "0.23",
        "threshold": "0.05",
        "triggered_retrain": "0",
        "baseline_size": "1000",
        "current_size": "200",
        "run_at": _now(),
    })
    r.expire(k.mon.drift_run("cluster", "run-001"), TTL.DRIFT_RUN)
    r.set(k.mon.latest_drift_run_id("cluster"), "run-001", ex=TTL.DRIFT_RUN)
    r.hset(k.mon.alert("alert-001"), mapping={
        "severity": "warning",
        "message": "Drift detected for cluster model",
        "fired_at": _now(),
        "resolved_at": "",
    })
    r.expire(k.mon.alert("alert-001"), TTL.ALERT_STATE)
    r.sadd(k.mon.active_alerts(), "alert-001")
    r.sadd(k.mon.suppressed_alerts(), "alert-old-001")
    r.expire(k.mon.suppressed_alerts(), TTL.ALERT_STATE)
    r.zadd(k.mon.metric_ts("seg_latency_p99"), {str(_ms()): _ms()})
    r.expire(k.mon.metric_ts("seg_latency_p99"), TTL.METRIC_SAMPLE)
    r.hset(k.mon.health_heartbeat("segmentation-service"), mapping={
        "status": "healthy",
        "last_seen_at": _now(),
        "version": "1.0.0",
    })
    r.expire(k.mon.health_heartbeat("segmentation-service"), TTL.HEALTH_HEARTBEAT)
    r.set(k.mon.retrain_trigger("cluster"), "1", ex=TTL.DRIFT_RUN)
    return 9


def seed_trace(r: redis.Redis, k: Keys, call_id: str) -> int:
    start_ms = _ms() - 850
    steps_written = 0

    for i, step in enumerate(PIPELINE_STEPS):
        step_ms = start_ms + i * 120
        duration = 110 + i * 15
        r.hset(k.trace.step_detail(call_id, step), mapping={
            "service": f"{step.replace('_', '-')}-service",
            "status": "ok",
            "started_at": _now(),
            "ended_at": _now(),
            "duration_ms": str(duration),
            "error": "",
            "meta": json.dumps({"step_index": i}),
        })
        r.expire(k.trace.step_detail(call_id, step), TTL.TRACE_STEP)
        r.zadd(k.trace.steps_timeline(call_id), {step: step_ms})
        r.zadd(k.trace.step_latency_samples(step), {call_id: duration})
        steps_written += 2

    r.expire(k.trace.steps_timeline(call_id), TTL.TRACE_JOB)

    r.set(k.trace.pipeline_summary(call_id), json.dumps({
        "call_id": call_id,
        "tenant": k.tenant,
        "status": "completed",
        "path": "cluster",
        "total_duration_ms": 850,
        "steps": [{"step": s, "status": "ok"} for s in PIPELINE_STEPS],
        "started_at": _now(),
        "completed_at": _now(),
    }), ex=TTL.TRACE_JOB)

    r.zadd(k.trace.completed_jobs(), {call_id: _ms()})
    r.expire(k.trace.completed_jobs(), TTL.TRACE_COMPLETED)

    r.sadd(k.trace.active_jobs(), "in-flight-call-123")
    r.expire(k.trace.active_jobs(), TTL.TRACE_ACTIVE)

    r.zadd(k.trace.pipeline_latency_samples(), {call_id: 850})
    r.expire(k.trace.pipeline_latency_samples(), TTL.METRIC_SAMPLE)

    return steps_written + 4


# ─── main ────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Seed DragonflyDB with test data")
    parser.add_argument("--flush", action="store_true",
                        help="Delete existing tenantA/tenantB keys before seeding")
    args = parser.parse_args()

    r = connect()

    tenant_a = _env("TEST_TENANT_A", "tenantA")
    tenant_b = _env("TEST_TENANT_B", "tenantB")
    tenants  = [tenant_a, tenant_b]

    if args.flush:
        for t in tenants:
            deleted = flush_tenant_keys(r, t)
            print(f"[seed] Flushed {deleted} keys for {t}")

    total = 0

    print("[seed] Seeding GLOBAL keys …")
    total += seed_global(r, tenants)

    for tenant in tenants:
        call_id = f"test-call-001"
        k = Keys(tenant)
        print(f"[seed] Seeding all namespaces for {tenant} …")
        total += seed_seg(r, k, call_id)
        total += seed_ml(r, k, call_id)
        total += seed_fs(r, k)
        total += seed_intel(r, k, call_id)
        total += seed_llm(r, k)
        total += seed_gw(r, k)
        total += seed_mon(r, k)
        total += seed_trace(r, k, call_id)

    print(f"[seed] Done — seeded {total} keys across {len(tenants)} tenants.")


if __name__ == "__main__":
    main()
