"""Kafka consumer factory for the llm-service."""
import json

from kafka import KafkaConsumer

from config import KAFKA_BROKER, INPUT_TOPIC


def create_consumer():
    """Create and return a KafkaConsumer for the LLM input topic."""
    return KafkaConsumer(
        INPUT_TOPIC,
        bootstrap_servers=KAFKA_BROKER,
        value_deserializer=lambda x: json.loads(x.decode("utf-8")),
        enable_auto_commit=True,
        group_id="llm-service-group-v2",
        auto_offset_reset="latest"
    )
