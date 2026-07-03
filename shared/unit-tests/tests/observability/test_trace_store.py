import asyncio

from observability.trace_context import TraceContext
from observability.trace_store import set_trace_context, get_trace_context, clear_trace_context


def make_ctx(trace_id: str, span_id: str) -> TraceContext:
    return TraceContext(trace_id=trace_id, span_id=span_id)


def test_set_get_clear_trace_context():
    ctx = make_ctx("a" * 32, "b" * 16)
    set_trace_context(ctx)
    assert get_trace_context() is ctx
    clear_trace_context()
    fresh = get_trace_context()
    assert fresh is not ctx
    assert len(fresh.trace_id) == 32
    assert len(fresh.span_id) == 16


async def _worker(trace_id: str):
    ctx = make_ctx(trace_id, trace_id[:16])
    set_trace_context(ctx)
    await asyncio.sleep(0)
    return get_trace_context().trace_id


def test_contextvar_isolation_between_async_tasks():
    async def run():
        return await asyncio.gather(_worker("a" * 32), _worker("b" * 32))

    assert asyncio.run(run()) == ["a" * 32, "b" * 32]
