from common.assertions import assert_status, assert_json_has_keys
from common.schemas import INTELLIGENCE_REQUEST

def test_intelligence_decision(clients):
    r = clients["intelligence_service"].post("/intelligence/decision", json=INTELLIGENCE_REQUEST)
    assert_status(r)
    body = r.json()
    assert_json_has_keys(body, ["decision", "confidence", "policy_version"])
    assert body["decision"] in {"approve", "review", "reject"}
    assert 0 <= body["confidence"] <= 1
