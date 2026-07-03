from kafka import KafkaConsumer
import json
from config import KAFKA_BROKER, INPUT_TOPIC

def create_consumer():
    return KafkaConsumer(
        INPUT_TOPIC,
        bootstrap_servers=KAFKA_BROKER,
        value_deserializer=lambda x: json.loads(x.decode()),
        enable_auto_commit=True,
        group_id="intelligence-router-v4",
        auto_offset_reset="latest"
    )
