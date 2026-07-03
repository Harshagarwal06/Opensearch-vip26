"""Kafka consumer factory for the segmentation service."""
import json

from kafka import KafkaConsumer

from config import INPUT_TOPIC, KAFKA_BROKER


def create_consumer():
    """Create and return a configured KafkaConsumer for the input topic."""
    return KafkaConsumer(
        INPUT_TOPIC,
        bootstrap_servers=KAFKA_BROKER,
        value_deserializer=lambda x: json.loads(x.decode()),
        group_id='segmentation-service'
    )
