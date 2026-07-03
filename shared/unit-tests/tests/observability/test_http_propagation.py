from observability.http_propagation import build_outgoing_headers
from observability.trace_context import TraceContext
from observability.trace_store import set_trace_context


def test_build_outgoing_headers_uses_current_context_and_preserves_existing_headers():
    ctx = TraceContext(trace_id="a" * 32, span_id="b" * 16, tracestate="vendor=value", correlation_id="corr-1")
    set_trace_context(ctx)
    headers = build_outgoing_headers({"authorization": "Bearer token"})
    assert headers["authorization"] == "Bearer token"
    assert headers["traceparent"] == ctx.to_traceparent()
    assert headers["x-trace-id"] == ctx.trace_id
    assert headers["tracestate"] == "vendor=value"
    assert headers["x-correlation-id"] == "corr-1"
