import logging
import sys
from typing import Optional

from pythonjsonlogger import jsonlogger
from observability.trace_store import get_trace_context


class TraceContextFilter(logging.Filter):
    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        ctx = get_trace_context()
        record.service_name = self.service_name
        record.trace_id = ctx.trace_id
        record.span_id = ctx.span_id
        record.parent_span_id = ctx.parent_span_id
        record.correlation_id = ctx.correlation_id
        return True


def configure_logging(service_name: str, level: str = "INFO", logger_name: Optional[str] = None) -> logging.Logger:
    logger = logging.getLogger(logger_name)
    logger.handlers.clear()
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(TraceContextFilter(service_name))
    handler.setFormatter(jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s %(service_name)s %(trace_id)s %(span_id)s %(parent_span_id)s %(correlation_id)s"
    ))
    logger.addHandler(handler)
    logger.propagate = False
    return logger
