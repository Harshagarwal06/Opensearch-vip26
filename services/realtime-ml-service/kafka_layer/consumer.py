"""Kafka consumer factory for the realtime-ml service."""
import json

from kafka import KafkaConsumer

from config import KAFKA_BROKER, INPUT_TOPIC


def create_consumer():
    """Create and return a configured KafkaConsumer for the input topic."""
    return KafkaConsumer(
        INPUT_TOPIC,
        bootstrap_servers=KAFKA_BROKER,
        value_deserializer=lambda x: json.loads(x.decode()),
        group_id='realtime-ml-service',
    )
