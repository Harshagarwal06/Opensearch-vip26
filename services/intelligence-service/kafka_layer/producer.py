from kafka import KafkaProducer
import json
from config import KAFKA_BROKER

producer = KafkaProducer(
    bootstrap_servers=KAFKA_BROKER,
    value_serializer=lambda v: json.dumps(v).encode()
)

def send(topic, data):
    producer.send(topic, data)
