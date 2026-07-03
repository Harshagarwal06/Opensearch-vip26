from common.assertions import assert_status, assert_json_has_keys
from common.data_factory import ingestion_payload

def test_ingestion_validate_and_accept(clients):
    payload = ingestion_payload()
    validate = clients["ingestion_service"].post("/ingestion/validate", json=payload)
    assert_status(validate)
    assert validate.json()["valid"] is True

    accepted = clients["ingestion_service"].post("/ingestion/events", json=payload)
    assert_status(accepted)
    body = accepted.json()
    assert_json_has_keys(body, ["accepted", "event_id", "entity_id"])
    assert body["accepted"] is True
