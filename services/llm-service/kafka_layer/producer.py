"""Kafka producer helpers for the llm-service."""
import json

from kafka import KafkaProducer

from config import KAFKA_BROKER, DLQ_TOPIC

_producer = None

def get_producer():
    global _producer
    if _producer is None:
        try:
            _producer = KafkaProducer(
                bootstrap_servers=KAFKA_BROKER,
                value_serializer=lambda v: json.dumps(v).encode(),
            )
        except Exception as e:
            print(f"Warning: Failed to connect to Kafka: {e}")
    return _producer

def send(topic, data):
    """Send *data* to *topic*."""
    p = get_producer()
    if p:
        p.send(topic, data)

def send_dlq(data):
    """Send *data* to the dead-letter queue."""
    p = get_producer()
    if p:
        p.send(DLQ_TOPIC, data)
