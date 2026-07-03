from common.assertions import assert_status, assert_health_response

HEALTH_PATHS = {
    "api_gateway": "/gateway/health",
    "feature_store": "/feature-store/health",
    "intelligence_service": "/intelligence/health",
    "llm_service": "/llm/health",
    "analytics_monitoring_service": "/analytics/health",
    "ingestion_service": "/ingestion/health",
    "realtime_ml_service": "/realtime-ml/health",
    "segmentation_service": "/segmentation/health",
}

READY_PATHS = {
    "api_gateway": "/gateway/ready",
    "feature_store": "/feature-store/ready",
    "intelligence_service": "/intelligence/ready",
    "llm_service": "/llm/ready",
    "analytics_monitoring_service": "/analytics/ready",
    "ingestion_service": "/ingestion/ready",
    "realtime_ml_service": "/realtime-ml/ready",
    "segmentation_service": "/segmentation/ready",
}

def test_all_services_health(clients):
    for name, path in HEALTH_PATHS.items():
        r = clients[name].get(path)
        assert_status(r)
        assert_health_response(r.json())

def test_all_services_readiness(clients):
    for name, path in READY_PATHS.items():
        r = clients[name].get(path)
        assert_status(r)
        body = r.json()
        assert body["status"] in {"ready", "ok"}
