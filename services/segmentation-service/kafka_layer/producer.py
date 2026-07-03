"""Kafka producer factory and send utilities for the segmentation service."""
import json

from kafka import KafkaProducer

from config import DLQ_TOPIC, KAFKA_BROKER

_producer = KafkaProducer(
    bootstrap_servers=KAFKA_BROKER,
    value_serializer=lambda v: json.dumps(v).encode()
)


def send(topic, data):
    """Send data to the specified Kafka topic."""
    _producer.send(topic, data)


def send_dlq(data):
    """Send data to the dead-letter queue topic."""
    _producer.send(DLQ_TOPIC, data)
