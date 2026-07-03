import pytest

pytest.importorskip("fastapi")
pytest.importorskip("starlette.testclient")

from fastapi import FastAPI
from starlette.testclient import TestClient

from observability.fastapi_middleware import TraceContextMiddleware
from observability.trace_store import get_trace_context


def test_fastapi_middleware_extracts_and_injects_trace_headers():
    app = FastAPI()
    app.add_middleware(TraceContextMiddleware)

    @app.get("/ctx")
    def ctx():
        active = get_trace_context()
        return {
            "trace_id": active.trace_id,
            "span_id": active.span_id,
            "parent_span_id": active.parent_span_id,
            "correlation_id": active.correlation_id,
        }

    traceparent = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    client = TestClient(app)
    response = client.get("/ctx", headers={"traceparent": traceparent, "x-correlation-id": "corr-123"})
    assert response.status_code == 200
    body = response.json()
    assert body["trace_id"] == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert body["parent_span_id"] == "00f067aa0ba902b7"
    assert body["correlation_id"] == "corr-123"
    assert response.headers["traceparent"].startswith("00-4bf92f3577b34da6a3ce929d0e0e4736-")
    assert response.headers["x-trace-id"] == "4bf92f3577b34da6a3ce929d0e0e4736"
