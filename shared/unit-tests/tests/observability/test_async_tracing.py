import asyncio

from observability.async_tracing import async_span, sync_span, traced
from observability.trace_context import TraceContext
from observability.trace_store import set_trace_context, get_trace_context


def test_sync_span_creates_child_and_restores_parent():
    parent = TraceContext(trace_id="a" * 32, span_id="b" * 16)
    set_trace_context(parent)
    with sync_span("unit.sync") as child:
        assert child.trace_id == parent.trace_id
        assert child.parent_span_id == parent.span_id
        assert get_trace_context().span_id == child.span_id
    assert get_trace_context().span_id == parent.span_id


def test_async_span_creates_child_and_restores_parent():
    async def run():
        parent = TraceContext(trace_id="c" * 32, span_id="d" * 16)
        set_trace_context(parent)
        async with async_span("unit.async") as child:
            assert child.trace_id == parent.trace_id
            assert child.parent_span_id == parent.span_id
            assert get_trace_context().span_id == child.span_id
        assert get_trace_context().span_id == parent.span_id
    asyncio.run(run())


def test_traced_decorator_supports_sync_function():
    parent = TraceContext(trace_id="e" * 32, span_id="f" * 16)
    set_trace_context(parent)

    @traced("sync.decorated")
    def fn():
        return get_trace_context().parent_span_id

    assert fn() == parent.span_id
    assert get_trace_context().span_id == parent.span_id


def test_traced_decorator_supports_async_function():
    async def run():
        parent = TraceContext(trace_id="1" * 32, span_id="2" * 16)
        set_trace_context(parent)

        @traced("async.decorated")
        async def fn():
            return get_trace_context().parent_span_id

        assert await fn() == parent.span_id
        assert get_trace_context().span_id == parent.span_id
    asyncio.run(run())
