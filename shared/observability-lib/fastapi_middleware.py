try:
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request
except Exception:  # pragma: no cover
    BaseHTTPMiddleware = object  # type: ignore
    Request = object  # type: ignore

from observability.constants import (
    TRACEPARENT_HEADER,
    TRACESTATE_HEADER,
    CORRELATION_ID_HEADER,
    LEGACY_TRACE_ID_HEADER,
)
from observability.trace_context import create_or_extract_context
from observability.trace_store import set_trace_context, get_trace_context, clear_trace_context


class TraceContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        ctx = create_or_extract_context(
            traceparent=request.headers.get(TRACEPARENT_HEADER),
            tracestate=request.headers.get(TRACESTATE_HEADER),
            correlation_id=request.headers.get(CORRELATION_ID_HEADER),
            legacy_trace_id=request.headers.get(LEGACY_TRACE_ID_HEADER),
        )
        set_trace_context(ctx)
        try:
            response = await call_next(request)
            active = get_trace_context()
            response.headers[TRACEPARENT_HEADER] = active.to_traceparent()
            response.headers[LEGACY_TRACE_ID_HEADER] = active.trace_id
            if active.tracestate:
                response.headers[TRACESTATE_HEADER] = active.tracestate
            if active.correlation_id:
                response.headers[CORRELATION_ID_HEADER] = active.correlation_id
            return response
        finally:
            clear_trace_context()
