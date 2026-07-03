"""JSON-structured logger for the intelligence-service."""
import json
import logging
import sys
import time

from config import SERVICE_NAME, LOG_LEVEL


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects."""

    def format(self, record):
        """Return a JSON string representation of *record*."""
        return json.dumps({
            "ts_ms": int(time.time() * 1000),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "message": record.getMessage(),
            "event": getattr(record, "event", None),
            "call_id": getattr(record, "call_id", None),
            "cluster_id": getattr(record, "cluster_id", None),
            "latency_ms": getattr(record, "latency_ms", None),
        })


class _LoggerState:  # pylint: disable=too-few-public-methods
    """Internal singleton state for the logger."""

    instance = None


def get_logger():
    """Return the shared JSON logger, creating it on first call."""
    if _LoggerState.instance is not None:
        return _LoggerState.instance
    logger = logging.getLogger(SERVICE_NAME)
    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.handlers = [handler]
    logger.propagate = False
    _LoggerState.instance = logger
    return logger
