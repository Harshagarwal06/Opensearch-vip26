import json, logging, sys, time
from config import SERVICE_NAME, LOG_LEVEL
class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({
            'ts_ms': int(time.time()*1000),
            'level': record.levelname,
            'service': SERVICE_NAME,
            'message': record.getMessage(),
            'event': getattr(record, 'event', None),
            'call_id': getattr(record, 'call_id', None),
            'latency_ms': getattr(record, 'latency_ms', None),
        })
_logger=None

def get_logger():
    global _logger
    if _logger: return _logger
    logger=logging.getLogger(SERVICE_NAME)
    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))
    h=logging.StreamHandler(sys.stdout)
    h.setFormatter(JsonFormatter())
    logger.handlers=[h]
    logger.propagate=False
    _logger=logger
    return logger
