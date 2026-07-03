"""Environment-driven configuration for the llm-service."""
import os

KAFKA_BROKER = os.getenv("KAFKA_BROKER", "kafka:9092")
INPUT_TOPIC = os.getenv("INPUT_TOPIC", "llm-tasks")
OUTPUT_TOPIC = os.getenv("OUTPUT_TOPIC", "llm-results")
DLQ_TOPIC = os.getenv("DLQ_TOPIC", "llm-dlq")
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "16"))
FLUSH_INTERVAL = float(os.getenv("FLUSH_INTERVAL", "5.0"))
SERVICE_NAME = "llm-service"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
