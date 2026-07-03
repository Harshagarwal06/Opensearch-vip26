from typing import Iterable
import requests

VALID_DRAGONFLAGS = {"INGESTED", "QUEUED", "PROCESSING", "COMPLETED", "FAILED", "UNKNOWN"}

def assert_status(response: requests.Response, expected: int = 200) -> None:
    assert response.status_code == expected, f"expected={expected}, actual={response.status_code}, body={response.text}"

def assert_json_has_keys(data: dict, keys: Iterable[str]) -> None:
    for key in keys:
        assert key in data, f"missing key: {key}; body={data}"

def assert_health_response(data: dict) -> None:
    assert_json_has_keys(data, ["status", "service"])
    assert data["status"] in {"ok", "healthy", "ready"}

def assert_dragonflag(flag: str) -> None:
    assert flag in VALID_DRAGONFLAGS, f"invalid dragonflag={flag}"

def assert_prediction_response(data: dict) -> None:
    assert_json_has_keys(data, ["prediction", "model_version"])
    assert isinstance(data["prediction"], (int, float, str, dict))

def assert_segment_response(data: dict) -> None:
    assert_json_has_keys(data, ["segment_id", "confidence", "model_version"])
    assert isinstance(data["segment_id"], int)
    assert 0 <= float(data["confidence"]) <= 1
