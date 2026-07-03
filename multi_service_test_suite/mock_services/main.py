import time
import uuid
from typing import Dict, Any
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Enterprise Mock Services", version="1.0.0")

@app.get("/")
def read_root():
    return {
        "message": "Enterprise Mock Services are running",
        "endpoints": {
            "health": "/gateway/health",
            "ready": "/gateway/ready",
            "routes": "/gateway/routes",
            "docs": "/docs"
        }
    }

jobs: Dict[str, Dict[str, Any]] = {}
features: Dict[str, Dict[str, Any]] = {
    "user-123": {"age": 25, "income": 50000, "score": 3}
}
analytics_events = []

class SegmentRequest(BaseModel):
    features: list[float] = Field(..., min_length=3, max_length=3)

class BatchRecord(BaseModel):
    id: str
    features: list[float] = Field(..., min_length=3, max_length=3)

class BatchSegmentRequest(BaseModel):
    records: list[BatchRecord]

class FeatureRequest(BaseModel):
    entity_id: str
    feature_names: list[str]

class IngestionEvent(BaseModel):
    event_id: str
    entity_id: str
    payload: dict

class RealtimeMLRequest(BaseModel):
    entity_id: str
    features: list[float]

class IntelligenceRequest(BaseModel):
    entity_id: str
    signals: dict

class LLMRequest(BaseModel):
    prompt: str
    context: dict | None = None

class AnalyticsEvent(BaseModel):
    event_name: str
    attributes: dict

SERVICES = {
    "gateway": "api-gateway",
    "feature-store": "feature-store",
    "intelligence": "intelligence-service",
    "llm": "llm-service",
    "analytics": "analytics-monitoring-service",
    "ingestion": "ingestion-service",
    "realtime-ml": "realtime-ml-service",
    "segmentation": "segmentation-service",
}

def _health(service: str):
    return {"status": "ok", "service": service}

def _ready(service: str):
    return {"status": "ready", "service": service}

def _segment(features_list: list[float]) -> dict:
    income = features_list[1]
    segment_id = 2 if income >= 80000 else 1
    return {"segment_id": segment_id, "confidence": 0.91, "model_version": "mock-kmeans-v1"}

# API Gateway
@app.get("/gateway/health")
def gateway_health():
    return _health(SERVICES["gateway"])

@app.get("/gateway/ready")
def gateway_ready():
    return _ready(SERVICES["gateway"])

@app.get("/gateway/routes")
def gateway_routes():
    return {"routes": list(SERVICES.values())}

@app.get("/gateway/auth/validate")
def gateway_auth_validate(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    return {"valid": True, "principal": "test-user"}

# Feature Store
@app.get("/health")
def generic_health():
    return _health("mock-service")

@app.get("/ready")
def generic_ready():
    return _ready("mock-service")

@app.get("/feature-store/health")
def feature_health():
    return _health(SERVICES["feature-store"])

@app.get("/feature-store/ready")
def feature_ready():
    return _ready(SERVICES["feature-store"])

@app.post("/feature-store/features")
def get_features(req: FeatureRequest):
    entity = features.get(req.entity_id, {})
    return {"entity_id": req.entity_id, "features": {k: entity.get(k) for k in req.feature_names}, "freshness_ms": 100}

@app.post("/feature-store/features/write")
def write_features(event: IngestionEvent):
    features[event.entity_id] = event.payload
    return {"written": True, "entity_id": event.entity_id}

# Intelligence Service
@app.get("/intelligence/health")
def intelligence_health():
    return _health(SERVICES["intelligence"])

@app.get("/intelligence/ready")
def intelligence_ready():
    return _ready(SERVICES["intelligence"])

@app.post("/intelligence/decision")
def decision(req: IntelligenceRequest):
    score = float(req.signals.get("score", 0.5))
    return {"decision": "approve" if score >= 0.5 else "review", "confidence": 0.88, "policy_version": "p1"}

# LLM Service
@app.get("/llm/health")
def llm_health():
    return _health(SERVICES["llm"])

@app.get("/llm/ready")
def llm_ready():
    return _ready(SERVICES["llm"])

@app.post("/llm/generate")
def llm_generate(req: LLMRequest):
    return {"text": "Customer is in a stable segment with moderate opportunity.", "model": "mock-llm", "tokens": 9}

@app.post("/llm/embedding")
def llm_embedding(req: LLMRequest):
    return {"embedding": [0.1, 0.2, 0.3], "model": "mock-embedding"}

# Analytics Monitoring Service
@app.get("/analytics/health")
def analytics_health():
    return _health(SERVICES["analytics"])

@app.get("/analytics/ready")
def analytics_ready():
    return _ready(SERVICES["analytics"])

@app.post("/analytics/events")
def analytics_event(event: AnalyticsEvent):
    analytics_events.append(event.model_dump())
    return {"accepted": True, "event_count": len(analytics_events)}

@app.get("/analytics/metrics-lite")
def metrics_lite():
    return {"request_count": len(analytics_events), "error_count": 0, "p95_latency_ms": 42}

@app.get("/analytics/traces/{trace_id}")
def trace_lookup(trace_id: str):
    return {"trace_id": trace_id, "found": True, "span_count": 5}

# Ingestion Service
@app.get("/ingestion/health")
def ingestion_health():
    return _health(SERVICES["ingestion"])

@app.get("/ingestion/ready")
def ingestion_ready():
    return _ready(SERVICES["ingestion"])

@app.post("/ingestion/events")
def ingest_event(event: IngestionEvent):
    features[event.entity_id] = event.payload
    return {"accepted": True, "event_id": event.event_id, "entity_id": event.entity_id}

@app.post("/ingestion/validate")
def validate_event(event: IngestionEvent):
    return {"valid": True, "schema_version": "v1"}

# Real-time ML Service
@app.get("/realtime-ml/health")
def realtime_health():
    return _health(SERVICES["realtime-ml"])

@app.get("/realtime-ml/ready")
def realtime_ready():
    return _ready(SERVICES["realtime-ml"])

@app.post("/realtime-ml/predict")
def realtime_predict(req: RealtimeMLRequest):
    return {"prediction": 0.82, "model_version": "rtml-v1", "entity_id": req.entity_id}

@app.post("/realtime-ml/drift/check")
def drift_check(req: RealtimeMLRequest):
    return {"drift_detected": False, "score": 0.03}

# Segmentation Service
@app.get("/segmentation/health")
def segmentation_health():
    return _health(SERVICES["segmentation"])

@app.get("/segmentation/ready")
def segmentation_ready():
    return _ready(SERVICES["segmentation"])

@app.post("/segmentation/segment")
def segment(req: SegmentRequest):
    return _segment(req.features)

@app.post("/segmentation/segment/batch")
def segment_batch(req: BatchSegmentRequest):
    return {"results": [{"id": r.id, **_segment(r.features)} for r in req.records]}

@app.post("/segmentation/segment/explain")
def segment_explain(req: SegmentRequest):
    result = _segment(req.features)
    return {**result, "top_features": ["income", "score", "age"]}

@app.post("/segmentation/segment/async")
def segment_async(req: SegmentRequest):
    job_id = str(uuid.uuid4())
    jobs[job_id] = {"dragonflag": "QUEUED", "created_at": time.time(), "result": _segment(req.features)}
    return {"job_id": job_id, "dragonflag": "QUEUED"}

@app.get("/segmentation/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        return {"job_id": job_id, "dragonflag": "UNKNOWN"}
    if time.time() - job["created_at"] > 1:
        job["dragonflag"] = "COMPLETED"
    return {"job_id": job_id, "dragonflag": job["dragonflag"]}

@app.get("/segmentation/jobs/{job_id}/result")
def job_result(job_id: str):
    job = jobs.get(job_id)
    if not job:
        return {"job_id": job_id, "dragonflag": "UNKNOWN", "result": None}
    job["dragonflag"] = "COMPLETED"
    return {"job_id": job_id, "dragonflag": "COMPLETED", "result": job["result"]}
