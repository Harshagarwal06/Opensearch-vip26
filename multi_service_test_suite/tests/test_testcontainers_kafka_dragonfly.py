import json
import time
import pytest
import redis
from kafka import KafkaConsumer, KafkaProducer
from testcontainers.kafka import KafkaContainer
from testcontainers.redis import RedisContainer

@pytest.mark.infra
def test_kafka_real_produce_consume():
    topic = "enterprise.service.test"
    with KafkaContainer() as kafka:
        bootstrap = kafka.get_bootstrap_server()
        producer = KafkaProducer(
            bootstrap_servers=bootstrap,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
        consumer = KafkaConsumer(
            topic,
            bootstrap_servers=bootstrap,
            auto_offset_reset="earliest",
            enable_auto_commit=True,
            group_id="enterprise-test-group",
            value_deserializer=lambda x: json.loads(x.decode("utf-8")),
            consumer_timeout_ms=10000,
        )
        event = {"event_id": "evt-test", "service": "ingestion-service"}
        producer.send(topic, event)
        producer.flush()
        received = None
        deadline = time.time() + 10
        while time.time() < deadline:
            for msg in consumer:
                received = msg.value
                break
            if received:
                break
        producer.close()
        consumer.close()
        assert received == event

@pytest.mark.infra
def test_dragonfly_redis_compatible_job_tracking():
    with RedisContainer() as redis_container:
        client = redis.Redis(
            host=redis_container.get_container_host_ip(),
            port=int(redis_container.get_exposed_port(6379)),
            decode_responses=True,
        )
        client.set("job:123:status", "COMPLETED", ex=60)
        client.set("job:123:result", json.dumps({"segment_id": 1}), ex=60)
        assert client.get("job:123:status") == "COMPLETED"
        assert json.loads(client.get("job:123:result"))["segment_id"] == 1
