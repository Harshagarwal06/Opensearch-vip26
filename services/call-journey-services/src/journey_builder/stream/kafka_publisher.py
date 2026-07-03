import json
import logging
from typing import Optional
from aiokafka import AIOKafkaProducer

from journey_builder.config import settings
from observability.async_tracing import async_span
from observability.kafka_propagation import build_kafka_headers, inject_trace_payload_fields

log = logging.getLogger(__name__)


class KafkaPublisher:
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.producer: Optional[AIOKafkaProducer] = None

    async def start(self):
        async with async_span("kafka.producer.start"):
            try:
                self.producer = AIOKafkaProducer(bootstrap_servers=settings.kafka_bootstrap)
                await self.producer.start()
                log.info("kafka_producer_started")
            except Exception as exc:
                log.warning("kafka_start_failed", extra={"error": str(exc)})
                self.producer = None

    async def stop(self):
        async with async_span("kafka.producer.stop"):
            if self.producer:
                await self.producer.stop()

    async def publish(self, topic: str, payload: dict, tenant_id: str | None = None, call_id: str | None = None):
        async with async_span("kafka.publish", topic=topic, tenant_id=tenant_id, call_id=call_id):
            enriched_payload = inject_trace_payload_fields(dict(payload))
            headers = build_kafka_headers(tenant_id=tenant_id, call_id=call_id, service_name=self.service_name)
            if not self.producer:
                log.info("kafka_publish_skipped_no_producer", extra={"topic": topic})
                return
            await self.producer.send_and_wait(topic, json.dumps(enriched_payload).encode("utf-8"), headers=headers)
