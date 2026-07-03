from common.assertions import assert_status, assert_json_has_keys
from common.schemas import ANALYTICS_EVENT

def test_analytics_event_and_metrics(clients):
    event_resp = clients["analytics_monitoring_service"].post("/analytics/events", json=ANALYTICS_EVENT)
    assert_status(event_resp)
    assert event_resp.json()["accepted"] is True

    metrics_resp = clients["analytics_monitoring_service"].get("/analytics/metrics-lite")
    assert_status(metrics_resp)
    body = metrics_resp.json()
    assert_json_has_keys(body, ["request_count", "error_count", "p95_latency_ms"])
    assert body["request_count"] >= 1

def test_trace_lookup(clients):
    trace_id = "12345678901234567890123456789012"
    r = clients["analytics_monitoring_service"].get(f"/analytics/traces/{trace_id}")
    assert_status(r)
    body = r.json()
    assert body["trace_id"] == trace_id
    assert body["found"] is True
