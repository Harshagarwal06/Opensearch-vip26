import logging

from observability.logging_config import configure_logging
from observability.trace_context import TraceContext
from observability.trace_store import set_trace_context


def test_logging_filter_injects_trace_fields():
    logger = configure_logging("unit-service", logger_name="unit-test-logger")
    ctx = TraceContext(trace_id="a" * 32, span_id="b" * 16, parent_span_id="c" * 16, correlation_id="corr-1")
    set_trace_context(ctx)

    record = logging.LogRecord(
        name="unit-test-logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello",
        args=(),
        exc_info=None,
    )
    handler = logger.handlers[0]
    for filt in handler.filters:
        filt.filter(record)

    assert record.service_name == "unit-service"
    assert record.trace_id == "a" * 32
    assert record.span_id == "b" * 16
    assert record.parent_span_id == "c" * 16
    assert record.correlation_id == "corr-1"
