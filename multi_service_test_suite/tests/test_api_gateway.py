from common.assertions import assert_status, assert_json_has_keys

def test_gateway_routes(clients):
    r = clients["api_gateway"].get("/gateway/routes")
    assert_status(r)
    body = r.json()
    assert_json_has_keys(body, ["routes"])
    assert "segmentation-service" in body["routes"]

def test_gateway_auth_valid(clients):
    r = clients["api_gateway"].get("/gateway/auth/validate")
    assert_status(r)
    assert r.json()["valid"] is True

def test_gateway_auth_missing_token(clients):
    r = clients["api_gateway"].get("/gateway/auth/validate", headers={"Authorization": ""})
    assert r.status_code in {401, 403}
