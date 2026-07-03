from observability.trace_context import (
    TraceContext,
    parse_traceparent,
    create_or_extract_context,
    create_new_context,
    inject_to_headers,
    extract_from_headers,
)

VALID_TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
VALID_PARENT_ID = "00f067aa0ba902b7"
VALID_TRACEPARENT = f"00-{VALID_TRACE_ID}-{VALID_PARENT_ID}-01"


def test_parse_valid_traceparent_creates_child_context():
    ctx = parse_traceparent(VALID_TRACEPARENT)
    assert ctx is not None
    assert ctx.trace_id == VALID_TRACE_ID
    assert ctx.parent_span_id == VALID_PARENT_ID
    assert ctx.span_id != VALID_PARENT_ID
    assert len(ctx.span_id) == 16
    assert ctx.trace_flags == "01"


def test_parse_invalid_traceparent_returns_none():
    assert parse_traceparent(None) is None
    assert parse_traceparent("bad") is None
    assert parse_traceparent("00-xyz-00f067aa0ba902b7-01") is None
    assert parse_traceparent(f"00-{'0'*32}-{VALID_PARENT_ID}-01") is None
    assert parse_traceparent(f"00-{VALID_TRACE_ID}-{'0'*16}-01") is None


def test_create_or_extract_uses_w3c_when_available():
    ctx = create_or_extract_context(
        traceparent=VALID_TRACEPARENT,
        tracestate="verint=tenantA",
        correlation_id="corr-123",
    )
    assert ctx.trace_id == VALID_TRACE_ID
    assert ctx.parent_span_id == VALID_PARENT_ID
    assert ctx.tracestate == "verint=tenantA"
    assert ctx.correlation_id == "corr-123"


def test_create_or_extract_uses_legacy_trace_id_when_traceparent_missing():
    legacy = "a" * 32
    ctx = create_or_extract_context(legacy_trace_id=legacy, correlation_id="corr-1")
    assert ctx.trace_id == legacy
    assert ctx.parent_span_id is None
    assert len(ctx.span_id) == 16
    assert ctx.correlation_id == "corr-1"


def test_create_or_extract_generates_new_context_when_missing_or_invalid():
    ctx = create_or_extract_context(traceparent="invalid", legacy_trace_id="bad")
    assert len(ctx.trace_id) == 32
    assert len(ctx.span_id) == 16
    assert ctx.parent_span_id is None


def test_trace_context_to_traceparent_and_child():
    ctx = TraceContext(trace_id=VALID_TRACE_ID, span_id=VALID_PARENT_ID, trace_flags="01")
    assert ctx.to_traceparent() == VALID_TRACEPARENT
    child = ctx.child()
    assert child.trace_id == ctx.trace_id
    assert child.parent_span_id == ctx.span_id
    assert child.span_id != ctx.span_id


def test_inject_to_headers_includes_required_and_optional_headers():
    ctx = TraceContext(
        trace_id=VALID_TRACE_ID,
        span_id=VALID_PARENT_ID,
        trace_flags="01",
        tracestate="verint=tenantA",
        correlation_id="corr-123",
    )
    headers = inject_to_headers(ctx)
    assert headers["traceparent"] == VALID_TRACEPARENT
    assert headers["x-trace-id"] == VALID_TRACE_ID
    assert headers["tracestate"] == "verint=tenantA"
    assert headers["x-correlation-id"] == "corr-123"


def test_extract_from_headers_is_case_insensitive():
    ctx = extract_from_headers({
        "TraceParent": VALID_TRACEPARENT,
        "TraceState": "verint=tenantA",
        "X-Correlation-ID": "corr-123",
    })
    assert ctx.trace_id == VALID_TRACE_ID
    assert ctx.parent_span_id == VALID_PARENT_ID
    assert ctx.tracestate == "verint=tenantA"
    assert ctx.correlation_id == "corr-123"


def test_as_payload_fields_contains_trace_metadata():
    ctx = create_new_context(correlation_id="corr-x", tracestate="vendor=value")
    payload = ctx.as_payload_fields()
    assert payload["trace_id"] == ctx.trace_id
    assert payload["span_id"] == ctx.span_id
    assert payload["traceparent"] == ctx.to_traceparent()
    assert payload["tracestate"] == "vendor=value"
    assert payload["correlation_id"] == "corr-x"
