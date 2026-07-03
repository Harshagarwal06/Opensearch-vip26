import json
import logging
from aiokafka import AIOKafkaConsumer

from journey_builder.config import settings
from journey_builder.models import EnrichedSegment
from journey_builder.orchestrator import build_default_orchestrator
from observability.async_tracing import async_span
from observability.kafka_propagation import extract_context_from_kafka_headers

log = logging.getLogger(__name__)


async def consume_forever():
    consumer = AIOKafkaConsumer(settings.kafka_input_topic, bootstrap_servers=settings.kafka_bootstrap)
    orchestrator = build_default_orchestrator()
    await consumer.start()
    try:
        async for msg in consumer:
            extract_context_from_kafka_headers(msg.headers)
            async with async_span("kafka.consume", topic=settings.kafka_input_topic):
                try:
                    payload = json.loads(msg.value.decode("utf-8"))
                    segments = [EnrichedSegment(**x) for x in payload.get("segments", [])]
                    await orchestrator.process_segments(segments)
                except Exception as exc:
                    log.exception("journey_consume_failed", extra={"error": str(exc)})
    finally:
        await consumer.stop()
