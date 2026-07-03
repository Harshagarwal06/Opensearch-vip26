"""Async Kafka producer — search analytics event emitter.

Emits one ``search_executed`` event per query to the configured Kafka topic.
The producer is initialised lazily on first use.  All operations are
non-blocking and non-fatal: failures are logged at DEBUG level so the
search API is never impacted by Kafka unavailability.

Event schema
------------
event_id             – UUID v4
event_type           – "search_executed"
timestamp            – Unix epoch (float)
tenant               – TENANT_ID env var
text_query           – raw query string or null
has_operators        – bool — true when DSL operators detected
filters_count        – number of FilterConstraint objects supplied
page / page_size     – pagination params
result_count_flat    – number of hits returned by flat index
result_count_nested  – number of hits returned by nested index
latency_ms           – total round-trip latency in milliseconds
cache_hit            – true when result was served from DragonflyDB

Configuration env vars
-----------------------
KAFKA_BOOTSTRAP_SERVERS      – comma-separated broker list (default: kafka:9092)
KAFKA_SEARCH_ANALYTICS_TOPIC – topic name (default: search-analytics)
TENANT_ID                    – tenant namespace (default: default)
"""
import asyncio
import json
import logging
import os
import time
import uuid

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP_SERVERS      = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
KAFKA_SEARCH_ANALYTICS_TOPIC = os.getenv("KAFKA_SEARCH_ANALYTICS_TOPIC", "search-analytics")
TENANT_ID                    = os.getenv("TENANT_ID", "default")

try:
    from aiokafka import AIOKafkaProducer
    _kafka_available = True
except ImportError:
    AIOKafkaProducer = None  # type: ignore[assignment,misc]
    _kafka_available = False
    logger.warning("[search-analytics] 'aiokafka' package not installed — analytics disabled")

_state: dict = {"producer": None}
_producer_lock = asyncio.Lock()


async def _get_producer():
    """Return the shared AIOKafkaProducer, starting it on first call."""
    if _state["producer"] is not None:
        return _state["producer"]
    if not _kafka_available:
        return None
    async with _producer_lock:
        if _state["producer"] is not None:          # double-checked after acquiring lock
            return _state["producer"]
        try:
            prod = AIOKafkaProducer(  # type: ignore[operator]
                bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                request_timeout_ms=3000,
                max_batch_size=65536,
                compression_type="lz4",
            )
            await prod.start()
            _state["producer"] = prod
            logger.info(
                "[search-analytics] Kafka producer connected → %s  topic=%s",
                KAFKA_BOOTSTRAP_SERVERS, KAFKA_SEARCH_ANALYTICS_TOPIC,
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("[search-analytics] Kafka producer init failed (non-fatal): %s", exc)
    return _state["producer"]


async def emit_search_event(
    req_dict: dict,
    result_count_flat: int,
    result_count_nested: int,
    latency_ms: float,
    cache_hit: bool = False,
) -> None:
    """Emit a search analytics event.  Fire-and-forget — never raises."""
    producer = await _get_producer()
    if producer is None:
        return

    text_q = req_dict.get("text_query") or ""
    event = {
        "event_id":            str(uuid.uuid4()),
        "event_type":          "search_executed",
        "timestamp":           time.time(),
        "tenant":              TENANT_ID,
        "text_query":          text_q,
        "has_operators":       bool(text_q and any(
                                   op in text_q.upper()
                                   for op in ("AND", "OR", "NOT", "NEAR", "NOTIN", "[START", "[END")
                               )),
        "filters_count":       len(req_dict.get("filters") or []),
        "page":                req_dict.get("page", 1),
        "page_size":           req_dict.get("page_size", 100),
        "result_count_flat":   result_count_flat,
        "result_count_nested": result_count_nested,
        "latency_ms":          round(latency_ms, 2),
        "cache_hit":           cache_hit,
    }
    try:
        await producer.send(KAFKA_SEARCH_ANALYTICS_TOPIC, value=event)  # type: ignore[union-attr]
        logger.debug("[search-analytics] event sent  query=%r  latency=%.1fms", text_q, latency_ms)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.debug("[search-analytics] send failed (non-fatal): %s", exc)


async def shutdown() -> None:
    """Gracefully flush and stop the Kafka producer on application shutdown."""
    if _state["producer"] is not None:
        try:
            await _state["producer"].stop()
            logger.info("[search-analytics] Kafka producer stopped gracefully")
        except Exception as exc:  # pylint: disable=broad-exception-caught
            logger.warning("[search-analytics] Kafka producer stop error (non-fatal): %s", exc)
        finally:
            _state["producer"] = None
