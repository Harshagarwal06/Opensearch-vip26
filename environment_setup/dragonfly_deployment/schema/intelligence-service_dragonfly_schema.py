# =============================================================================
# intelligence-service_dragonfly_schema.py
# =============================================================================
# Service  : intelligence-service
# Namespace: intel
# Owns keys: Label cache, similarity, LLM queue, circuit breakers
#
# This file is the CANONICAL schema for the intelligence-service service.
# It is maintained inside the independent dragonfly_schema_step project and
# distributed to the service directory by the sync script:
#
#   scripts/sync_schema.sh          (local / CI)
#   scripts/deploy_k8s.sh           (Kubernetes ConfigMap)
#
# DO NOT EDIT the copy in services/intelligence-service/dragonfly_schema.py directly.
# Always edit THIS file and run:  make sync
# =============================================================================
"""DragonflyDB schema definitions and keys."""

PIPELINE_STEPS = ["ingested", "segmented", "ml_enriched", "intel_routed", "llm_labeled", "indexed"]

class TTL:
    LOCK_DEFAULT = 30
    LOCK_LONG = 120
    CENTROIDS = 600
    EMBEDDING_CACHE = 3600
    SESSION = 3600
    RATE_WINDOW = 60
    REQUEST_DEDUP = 5
    CALL_STATUS = 86400
    CALL_SEGMENTS = 7200
    LABEL_CACHE = 43200
    SIMILARITY_RESULT = 7200
    LLM_RESULT_CACHE = 86400
    CIRCUIT_BREAKER = 300
    HEALTH_HEARTBEAT = 30
    TRACE_STEP = 604800
    TRACE_JOB = 604800
    TRACE_COMPLETED = 2592000
    TRACE_ACTIVE = 86400
    DRIFT_RUN = 604800
    ALERT_STATE = 2592000
    METRIC_SAMPLE = 259200
    AGENT_FEATURES = 86400


class Keys:
    def __init__(self, tenant: str):
        self.tenant = tenant
        self.seg = self.Seg(tenant)
        self.ml = self.Ml(tenant)
        self.fs = self.Fs(tenant)
        self.intel = self.Intel(tenant)
        self.llm = self.Llm(tenant)
        self.gw = self.Gw(tenant)
        self.mon = self.Mon(tenant)
        self.trace = self.Trace(tenant)

    @classmethod
    def global_(cls):
        return cls.Global()

    class Global:
        def tenants(self): return "global:tenants"
        def tenant_config(self, t): return f"global:tenant:{t}:config"
        def tenant_quota(self, t): return f"global:tenant:{t}:quota"
        def schema_version(self): return "global:schema_version"
        def feature_refresh_lock(self): return "global:feature_refresh:lock"
        def lock(self, resource): return f"global:lock:{resource}"

    class Seg:
        def __init__(self, tenant): self.t = tenant
        def centroids(self): return f"{self.t}:seg:centroids:v1"
        def call_status(self, id): return f"{self.t}:seg:call:{id}:status"
        def call_segments(self, id): return f"{self.t}:seg:call:{id}:segments"
        def processing_lock(self, id): return f"{self.t}:seg:call:{id}:lock"
        def metric_counter(self, metric): return f"{self.t}:seg:metrics:{metric}"
        def metric_latency_p99(self): return f"{self.t}:seg:metrics:latency:p99"
        def dlq_set(self): return f"{self.t}:seg:dlq:call_ids"
        def window_config(self): return f"{self.t}:seg:window_config"

    class Ml:
        def __init__(self, tenant): self.t = tenant
        def centroids(self): return f"{self.t}:ml:centroids:v1"
        def embedding_cache(self, hash): return f"{self.t}:ml:embed:{hash}"
        def model_meta(self, name): return f"{self.t}:ml:model:{name}:meta"
        def cluster_stats(self, id): return f"{self.t}:ml:cluster:{id}:stats"
        def rate_counter(self, type): return f"{self.t}:ml:rate:{type}"
        def metric_counter(self, metric): return f"{self.t}:ml:metrics:{metric}"
        def cluster_assignments(self): return f"{self.t}:ml:metrics:cluster_assignments"

    class Fs:
        def __init__(self, tenant): self.t = tenant
        def centroids(self): return f"{self.t}:fs:centroids:v1"
        def agent_features(self, id): return f"{self.t}:fs:agent:{id}:features"
        def topic_distribution(self): return f"{self.t}:fs:topic:dist"
        def intent_distribution(self): return f"{self.t}:fs:intent:dist"
        def model_artifact(self, name, ver): return f"{self.t}:fs:model:{name}:{ver}"
        def ttl_index(self): return f"{self.t}:fs:ttl_index"
        def write_lock(self, key): return f"{self.t}:fs:write_lock:{key}"
        def shard_health(self): return f"{self.t}:fs:shard:health"

    class Intel:
        def __init__(self, tenant): self.t = tenant
        def label_cache(self, hash): return f"{self.t}:intel:label:{hash}"
        def similarity_result(self, call_id): return f"{self.t}:intel:similarity:{call_id}"
        def llm_queue(self): return f"{self.t}:intel:llm_queue"
        def path_rate_counter(self, path): return f"{self.t}:intel:path:{path}:count"
        def thresholds(self): return f"{self.t}:intel:thresholds"
        def call_result(self, id): return f"{self.t}:intel:call:{id}:result"
        def circuit_breaker(self, service): return f"{self.t}:intel:cb:{service}:state"

    class Llm:
        def __init__(self, tenant): self.t = tenant
        def result_cache(self, hash): return f"{self.t}:llm:result:{hash}"
        def batch_status(self, id): return f"{self.t}:llm:batch:{id}:status"
        def rate_counter(self, provider, type): return f"{self.t}:llm:rate:{provider}:{type}"
        def prompt_cache(self, hash): return f"{self.t}:llm:prompt:{hash}"
        def metric_counter(self, metric): return f"{self.t}:llm:metrics:{metric}"
        def circuit_breaker(self, provider): return f"{self.t}:llm:cb:{provider}:state"

    class Gw:
        def __init__(self, tenant): self.t = tenant
        def session(self, hash): return f"{self.t}:gw:session:{hash}"
        def rate_limit_ip(self, ip, window="1min"): return f"{self.t}:gw:rl:ip:{ip}:{window}"
        def rate_limit_user(self, id, window="1min"): return f"{self.t}:gw:rl:user:{id}:{window}"
        def request_dedup(self, hash): return f"{self.t}:gw:dedup:{hash}"
        def response_cache(self, hash): return f"{self.t}:gw:cache:{hash}"
        def circuit_breaker(self, service): return f"{self.t}:gw:cb:{service}:state"
        def metric_counter(self, metric): return f"{self.t}:gw:metrics:{metric}"
        def metric_latency_p99(self): return f"{self.t}:gw:metrics:latency:p99"

    class Mon:
        def __init__(self, tenant): self.t = tenant
        def drift_run(self, model, run_id): return f"{self.t}:mon:drift:{model}:{run_id}"
        def latest_drift_run_id(self, model): return f"{self.t}:mon:drift:{model}:latest_run_id"
        def alert(self, id): return f"{self.t}:mon:alert:{id}"
        def active_alerts(self): return f"{self.t}:mon:alerts:active"
        def suppressed_alerts(self): return f"{self.t}:mon:alerts:suppressed"
        def metric_ts(self, metric): return f"{self.t}:mon:ts:{metric}"
        def health_heartbeat(self, service): return f"{self.t}:mon:health:{service}"
        def retrain_trigger(self, model): return f"{self.t}:mon:retrain:{model}:trigger"

    class Trace:
        def __init__(self, tenant): self.t = tenant
        def pipeline_summary(self, call_id): return f"{self.t}:trace:call:{call_id}:pipeline"
        def steps_timeline(self, call_id): return f"{self.t}:trace:call:{call_id}:steps"
        def step_detail(self, call_id, step): return f"{self.t}:trace:call:{call_id}:step:{step}"
        def active_jobs(self): return f"{self.t}:trace:active"
        def completed_jobs(self): return f"{self.t}:trace:completed"
        def failed_jobs(self): return f"{self.t}:trace:failed"
        def step_latency_samples(self, step): return f"{self.t}:trace:stats:step:{step}:latency"
        def pipeline_latency_samples(self): return f"{self.t}:trace:stats:pipeline:latency"

