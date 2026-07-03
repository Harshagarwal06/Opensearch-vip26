import pytest
from common.assertions import assert_status, assert_segment_response
from common.polling import poll_until
from common.data_factory import ingestion_payload
from common.schemas import FEATURE_REQUEST, REALTIME_ML_REQUEST, INTELLIGENCE_REQUEST, LLM_REQUEST, ANALYTICS_EVENT

@pytest.mark.e2e
def test_full_enterprise_journey(clients):
    payload = ingestion_payload()

    ingest = clients["ingestion_service"].post("/ingestion/events", json=payload)
    assert_status(ingest)

    feature_write = clients["feature_store"].post("/feature-store/features/write", json=payload)
    assert_status(feature_write)

    feature_read = clients["feature_store"].post("/feature-store/features", json=FEATURE_REQUEST)
    assert_status(feature_read)
    features = feature_read.json()["features"]
    segment_payload = {"features": [features["age"], features["income"], features["score"]]}

    async_job = clients["segmentation_service"].post("/segmentation/segment/async", json=segment_payload)
    assert_status(async_job)
    job_id = async_job.json()["job_id"]

    def status_call():
        r = clients["segmentation_service"].get(f"/segmentation/jobs/{job_id}")
        assert_status(r)
        return r.json()

    final_status = poll_until(status_call, lambda x: x["dragonflag"] == "COMPLETED", timeout_seconds=10)
    assert final_status["dragonflag"] == "COMPLETED"

    segment_result = clients["segmentation_service"].get(f"/segmentation/jobs/{job_id}/result")
    assert_status(segment_result)
    segment_body = segment_result.json()["result"]
    assert_segment_response(segment_body)

    ml = clients["realtime_ml_service"].post("/realtime-ml/predict", json=REALTIME_ML_REQUEST)
    assert_status(ml)

    intelligence_payload = dict(INTELLIGENCE_REQUEST)
    intelligence_payload["signals"] = {"segment_id": segment_body["segment_id"], "score": ml.json()["prediction"]}
    decision = clients["intelligence_service"].post("/intelligence/decision", json=intelligence_payload)
    assert_status(decision)

    llm_payload = dict(LLM_REQUEST)
    llm_payload["context"] = {"segment": segment_body, "decision": decision.json()}
    llm = clients["llm_service"].post("/llm/generate", json=llm_payload)
    assert_status(llm)
    assert llm.json()["text"]

    analytics_payload = dict(ANALYTICS_EVENT)
    analytics_payload["attributes"] = {"job_id": job_id, "segment_id": segment_body["segment_id"]}
    analytics = clients["analytics_monitoring_service"].post("/analytics/events", json=analytics_payload)
    assert_status(analytics)
    assert analytics.json()["accepted"] is True
