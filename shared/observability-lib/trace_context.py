from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, MutableMapping, Optional
import re

from observability.constants import (
    TRACEPARENT_HEADER,
    TRACESTATE_HEADER,
    CORRELATION_ID_HEADER,
    LEGACY_TRACE_ID_HEADER,
    TRACEPARENT_VERSION,
    DEFAULT_TRACE_FLAGS,
)
from observability.ids import generate_trace_id, generate_span_id

_TRACEPARENT_RE = re.compile(
    r"^(?P<version>[0-9a-f]{2})-"
    r"(?P<trace_id>[0-9a-f]{32})-"
    r"(?P<span_id>[0-9a-f]{16})-"
    r"(?P<trace_flags>[0-9a-f]{2})$"
)
_HEX_32_RE = re.compile(r"^[0-9a-f]{32}$")
_HEX_16_RE = re.compile(r"^[0-9a-f]{16}$")


@dataclass(slots=True)
class TraceContext:
    trace_id: str
    span_id: str
    parent_span_id: Optional[str] = None
    trace_flags: str = DEFAULT_TRACE_FLAGS
    tracestate: Optional[str] = None
    correlation_id: Optional[str] = None
    baggage: dict[str, str] = field(default_factory=dict)

    def to_traceparent(self) -> str:
        return f"{TRACEPARENT_VERSION}-{self.trace_id}-{self.span_id}-{self.trace_flags}"

    def child(self) -> "TraceContext":
        return TraceContext(
            trace_id=self.trace_id,
            span_id=generate_span_id(),
            parent_span_id=self.span_id,
            trace_flags=self.trace_flags,
            tracestate=self.tracestate,
            correlation_id=self.correlation_id,
            baggage=dict(self.baggage),
        )

    def as_payload_fields(self) -> dict:
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "traceparent": self.to_traceparent(),
            "tracestate": self.tracestate,
            "correlation_id": self.correlation_id,
        }


def _valid_trace_id(value: str) -> bool:
    return bool(_HEX_32_RE.match(value)) and value != "0" * 32


def _valid_span_id(value: str) -> bool:
    return bool(_HEX_16_RE.match(value)) and value != "0" * 16


def parse_traceparent(traceparent: Optional[str]) -> Optional[TraceContext]:
    if not traceparent:
        return None
    match = _TRACEPARENT_RE.match(traceparent.strip().lower())
    if not match:
        return None
    trace_id = match.group("trace_id")
    parent_span_id = match.group("span_id")
    trace_flags = match.group("trace_flags")
    if not _valid_trace_id(trace_id) or not _valid_span_id(parent_span_id):
        return None
    return TraceContext(
        trace_id=trace_id,
        span_id=generate_span_id(),
        parent_span_id=parent_span_id,
        trace_flags=trace_flags,
    )


def create_new_context(correlation_id: Optional[str] = None, tracestate: Optional[str] = None) -> TraceContext:
    return TraceContext(
        trace_id=generate_trace_id(),
        span_id=generate_span_id(),
        parent_span_id=None,
        trace_flags=DEFAULT_TRACE_FLAGS,
        tracestate=tracestate,
        correlation_id=correlation_id,
    )


def create_or_extract_context(
    traceparent: Optional[str] = None,
    tracestate: Optional[str] = None,
    correlation_id: Optional[str] = None,
    legacy_trace_id: Optional[str] = None,
) -> TraceContext:
    ctx = parse_traceparent(traceparent)
    if ctx:
        ctx.tracestate = tracestate
        ctx.correlation_id = correlation_id
        return ctx

    if legacy_trace_id:
        legacy = legacy_trace_id.strip().lower()
        if _valid_trace_id(legacy):
            return TraceContext(
                trace_id=legacy,
                span_id=generate_span_id(),
                parent_span_id=None,
                trace_flags=DEFAULT_TRACE_FLAGS,
                tracestate=tracestate,
                correlation_id=correlation_id,
            )

    return create_new_context(correlation_id=correlation_id, tracestate=tracestate)


def extract_from_headers(headers: Mapping[str, str]) -> TraceContext:
    lowered = {k.lower(): v for k, v in headers.items()}
    return create_or_extract_context(
        traceparent=lowered.get(TRACEPARENT_HEADER),
        tracestate=lowered.get(TRACESTATE_HEADER),
        correlation_id=lowered.get(CORRELATION_ID_HEADER),
        legacy_trace_id=lowered.get(LEGACY_TRACE_ID_HEADER),
    )


def inject_to_headers(ctx: TraceContext, headers: Optional[MutableMapping[str, str]] = None) -> MutableMapping[str, str]:
    headers = headers or {}
    headers[TRACEPARENT_HEADER] = ctx.to_traceparent()
    headers[LEGACY_TRACE_ID_HEADER] = ctx.trace_id
    if ctx.tracestate:
        headers[TRACESTATE_HEADER] = ctx.tracestate
    if ctx.correlation_id:
        headers[CORRELATION_ID_HEADER] = ctx.correlation_id
    return headers
