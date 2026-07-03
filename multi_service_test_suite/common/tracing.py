import uuid

def make_traceparent() -> str:
    trace_id = uuid.uuid4().hex + uuid.uuid4().hex[:0]
    span_id = uuid.uuid4().hex[:16]
    return f"00-{trace_id[:32]}-{span_id}-01"
