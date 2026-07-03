from __future__ import annotations

from typing import Iterable, Optional

from observability.constants import (
    TRACEPARENT_HEADER,
    TRACESTATE_HEADER,
    CORRELATION_ID_HEADER,
    LEGACY_TRACE_ID_HEADER,
    TENANT_ID_HEADER,
    CALL_ID_HEADER,
    SERVICE_NAME_HEADER,
)
from observability.trace_context import create_or_extract_context, TraceContext
from observability.trace_store import get_trace_context, set_trace_context

KafkaHeaders = list[tuple[str, bytes]]


def _decode_header(headers: Optional[Iterable[tuple[str, bytes]]], name: str) -> Optional[str]:
    if not headers:
        return None
    lname = name.lower()
    for key, value in headers:
        if key.lower() == lname and value is not None:
            return value.decode("utf-8")
    return None


def extract_context_from_kafka_headers(headers: Optional[Iterable[tuple[str, bytes]]]) -> TraceContext:
    ctx = create_or_extract_context(
        traceparent=_decode_header(headers, TRACEPARENT_HEADER),
        tracestate=_decode_header(headers, TRACESTATE_HEADER),
        correlation_id=_decode_header(headers, CORRELATION_ID_HEADER),
        legacy_trace_id=_decode_header(headers, LEGACY_TRACE_ID_HEADER),
    )
    set_trace_context(ctx)
    return ctx


def build_kafka_headers(
    tenant_id: Optional[str] = None,
    call_id: Optional[str] = None,
    service_name: Optional[str] = None,
    ctx: Optional[TraceContext] = None,
    extra: Optional[dict[str, str]] = None,
) -> KafkaHeaders:
    ctx = ctx or get_trace_context()
    headers: KafkaHeaders = [
        (TRACEPARENT_HEADER, ctx.to_traceparent().encode("utf-8")),
        (LEGACY_TRACE_ID_HEADER, ctx.trace_id.encode("utf-8")),
    ]
    if ctx.tracestate:
        headers.append((TRACESTATE_HEADER, ctx.tracestate.encode("utf-8")))
    if ctx.correlation_id:
        headers.append((CORRELATION_ID_HEADER, ctx.correlation_id.encode("utf-8")))
    if tenant_id:
        headers.append((TENANT_ID_HEADER, tenant_id.encode("utf-8")))
    if call_id:
        headers.append((CALL_ID_HEADER, call_id.encode("utf-8")))
    if service_name:
        headers.append((SERVICE_NAME_HEADER, service_name.encode("utf-8")))
    for key, value in (extra or {}).items():
        headers.append((key, str(value).encode("utf-8")))
    return headers


def inject_trace_payload_fields(payload: dict) -> dict:
    payload.update(get_trace_context().as_payload_fields())
    return payload
