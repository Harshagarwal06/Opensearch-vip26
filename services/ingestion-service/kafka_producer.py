from kafka import KafkaProducer
import json
from config import KAFKA_BROKER, KAFKA_TOPIC
producer = KafkaProducer(bootstrap_servers=KAFKA_BROKER, value_serializer=lambda v: json.dumps(v).encode())

def publish_call(payload):
    producer.send(KAFKA_TOPIC, payload)

def publish_batch(payloads):
    for p in payloads:
        producer.send(KAFKA_TOPIC, p)
