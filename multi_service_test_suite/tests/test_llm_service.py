from common.assertions import assert_status, assert_json_has_keys
from common.schemas import LLM_REQUEST

def test_llm_generate(clients):
    r = clients["llm_service"].post("/llm/generate", json=LLM_REQUEST)
    assert_status(r)
    body = r.json()
    assert_json_has_keys(body, ["text", "model", "tokens"])
    assert isinstance(body["text"], str)
    assert body["tokens"] > 0

def test_llm_embedding(clients):
    r = clients["llm_service"].post("/llm/embedding", json=LLM_REQUEST)
    assert_status(r)
    body = r.json()
    assert_json_has_keys(body, ["embedding", "model"])
    assert isinstance(body["embedding"], list)
    assert len(body["embedding"]) > 0
