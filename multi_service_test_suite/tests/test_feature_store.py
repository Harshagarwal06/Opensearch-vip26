from common.assertions import assert_status, assert_json_has_keys
from common.schemas import FEATURE_REQUEST, INGESTION_EVENT

def test_feature_write_and_read(clients):
    write_resp = clients["feature_store"].post("/feature-store/features/write", json=INGESTION_EVENT)
    assert_status(write_resp)
    assert write_resp.json()["written"] is True

    read_resp = clients["feature_store"].post("/feature-store/features", json=FEATURE_REQUEST)
    assert_status(read_resp)
    body = read_resp.json()
    assert_json_has_keys(body, ["entity_id", "features", "freshness_ms"])
    assert body["features"]["age"] == 25
    assert body["freshness_ms"] >= 0
