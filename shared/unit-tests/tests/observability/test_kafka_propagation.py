from observability.kafka_propagation import (
    build_kafka_headers,
    extract_context_from_kafka_headers,
    inject_trace_payload_fields,
)
from observability.trace_context import TraceContext
from observability.trace_store import set_trace_context, get_trace_context, clear_trace_context


def test_build_kafka_headers_contains_trace_and_domain_headers():
    ctx = TraceContext(
        trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
        span_id="00f067aa0ba902b7",
        tracestate="verint=tenantA",
        correlation_id="corr-123",
    )
    headers = build_kafka_headers(
        tenant_id="tenantA",
        call_id="call-123",
        service_name="journey-builder-service",
        ctx=ctx,
    )
    as_dict = {k: v.decode("utf-8") for k, v in headers}
    assert as_dict["traceparent"] == ctx.to_traceparent()
    assert as_dict["x-trace-id"] == ctx.trace_id
    assert as_dict["tracestate"] == "verint=tenantA"
    assert as_dict["x-correlation-id"] == "corr-123"
    assert as_dict["tenant-id"] == "tenantA"
    assert as_dict["call-id"] == "call-123"
    assert as_dict["service-name"] == "journey-builder-service"


def test_extract_context_from_kafka_headers_sets_context():
    traceparent = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    headers = [("traceparent", traceparent.encode()), ("x-correlation-id", b"corr-123")]
    ctx = extract_context_from_kafka_headers(headers)
    assert ctx.trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert ctx.parent_span_id == "00f067aa0ba902b7"
    assert ctx.correlation_id == "corr-123"
    assert get_trace_context().trace_id == ctx.trace_id


def test_inject_trace_payload_fields_adds_current_context():
    clear_trace_context()
    ctx = TraceContext(trace_id="a" * 32, span_id="b" * 16, correlation_id="corr-1")
    set_trace_context(ctx)
    payload = inject_trace_payload_fields({"hello": "world"})
    assert payload["hello"] == "world"
    assert payload["trace_id"] == "a" * 32
    assert payload["span_id"] == "b" * 16
    assert payload["correlation_id"] == "corr-1"
    assert payload["traceparent"] == ctx.to_traceparent()
