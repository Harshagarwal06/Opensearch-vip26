"""Structured JSON logging utility for the realtime-ml service."""
import json
import logging
import sys
import time

from config import LOG_LEVEL, SERVICE_NAME


class JsonFormatter(logging.Formatter):
    """Log formatter that outputs JSON-structured records."""

    def format(self, record):
        """Format a log record as a JSON string."""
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
    """Internal singleton state for the logger instance."""
    instance = None


def get_logger():
    """Return the singleton structured JSON logger."""
    if _LoggerState.instance is None:
        logger = logging.getLogger(SERVICE_NAME)
        logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.handlers = [handler]
        logger.propagate = False
        _LoggerState.instance = logger
    return _LoggerState.instance
