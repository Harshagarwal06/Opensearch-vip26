from typing import MutableMapping, Optional

from observability.trace_context import TraceContext, inject_to_headers
from observability.trace_store import get_trace_context


def build_outgoing_headers(headers: Optional[MutableMapping[str, str]] = None, ctx: Optional[TraceContext] = None) -> MutableMapping[str, str]:
    return inject_to_headers(ctx or get_trace_context(), headers)
