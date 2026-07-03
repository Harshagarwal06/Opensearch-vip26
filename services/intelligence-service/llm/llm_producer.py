from kafka import KafkaProducer
import json
from config import KAFKA_BROKER, LLM_TOPIC

producer = KafkaProducer(
    bootstrap_servers=KAFKA_BROKER,
    value_serializer=lambda v: json.dumps(v).encode()
)

def send_llm(seg):
    producer.send(LLM_TOPIC, seg)
