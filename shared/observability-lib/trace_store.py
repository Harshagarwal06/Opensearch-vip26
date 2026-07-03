from contextvars import ContextVar
from typing import Optional

from observability.trace_context import TraceContext, create_new_context

_current_context: ContextVar[Optional[TraceContext]] = ContextVar("trace_context", default=None)


def set_trace_context(ctx: TraceContext) -> TraceContext:
    _current_context.set(ctx)
    return ctx


def get_trace_context() -> TraceContext:
    ctx = _current_context.get()
    if ctx is None:
        ctx = create_new_context()
        _current_context.set(ctx)
    return ctx


def clear_trace_context() -> None:
    _current_context.set(None)
