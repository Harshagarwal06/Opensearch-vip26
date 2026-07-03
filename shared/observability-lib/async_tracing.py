from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager, contextmanager
from functools import wraps
from inspect import iscoroutinefunction
from typing import Any, AsyncIterator, Callable, Iterator

from observability.trace_context import TraceContext
from observability.trace_store import get_trace_context, set_trace_context

log = logging.getLogger(__name__)


@asynccontextmanager
async def async_span(name: str, **attributes: Any) -> AsyncIterator[TraceContext]:
    parent = get_trace_context()
    child = parent.child()
    set_trace_context(child)
    start = time.perf_counter()
    log.info("span_start", extra={"span_name": name, "span_attributes": attributes})
    try:
        yield child
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        log.info("span_end", extra={"span_name": name, "latency_ms": latency_ms, "span_attributes": attributes})
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        log.exception("span_error", extra={"span_name": name, "latency_ms": latency_ms, "error": str(exc), "span_attributes": attributes})
        raise
    finally:
        set_trace_context(parent)


@contextmanager
def sync_span(name: str, **attributes: Any) -> Iterator[TraceContext]:
    parent = get_trace_context()
    child = parent.child()
    set_trace_context(child)
    start = time.perf_counter()
    log.info("span_start", extra={"span_name": name, "span_attributes": attributes})
    try:
        yield child
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        log.info("span_end", extra={"span_name": name, "latency_ms": latency_ms, "span_attributes": attributes})
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        log.exception("span_error", extra={"span_name": name, "latency_ms": latency_ms, "error": str(exc), "span_attributes": attributes})
        raise
    finally:
        set_trace_context(parent)


def traced(name: str | None = None, **attributes: Any) -> Callable:
    def decorator(fn: Callable) -> Callable:
        span_name = name or f"{fn.__module__}.{fn.__name__}"
        if iscoroutinefunction(fn):
            @wraps(fn)
            async def async_wrapper(*args, **kwargs):
                async with async_span(span_name, **attributes):
                    return await fn(*args, **kwargs)
            return async_wrapper

        @wraps(fn)
        def wrapper(*args, **kwargs):
            with sync_span(span_name, **attributes):
                return fn(*args, **kwargs)
        return wrapper
    return decorator
