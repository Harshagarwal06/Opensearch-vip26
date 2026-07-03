"""
dragonfly_schema.py — Canonical DragonflyDB schema for the Call Intelligence Platform.
Copied from: environment_setup/dragonfly_deployment/schema/dragonfly_schema.py
"""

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

    class Seg:
        def __init__(self, tenant): self.t = tenant
        def centroids(self): return f"{self.t}:seg:centroids:v1"
        def call_status(self, id): return f"{self.t}:seg:call:{id}:status"
        def call_segments(self, id): return f"{self.t}:seg:call:{id}:segments"
        def processing_lock(self, id): return f"{self.t}:seg:call:{id}:lock"
        def metric_counter(self, metric): return f"{self.t}:seg:metrics:{metric}"

    class Ml:
        def __init__(self, tenant): self.t = tenant
        def centroids(self): return f"{self.t}:ml:centroids:v1"
        def embedding_cache(self, hash): return f"{self.t}:ml:embed:{hash}"
        def model_meta(self, name): return f"{self.t}:ml:model:{name}:meta"
        def cluster_stats(self, id): return f"{self.t}:ml:cluster:{id}:stats"

    class Fs:
        def __init__(self, tenant): self.t = tenant
        def centroids(self): return f"{self.t}:fs:centroids:v1"
        def agent_features(self, id): return f"{self.t}:fs:agent:{id}:features"
