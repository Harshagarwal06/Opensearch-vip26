"""Environment-driven configuration for the realtime-ml service."""
import os
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "kafka:9092")
INPUT_TOPIC = os.getenv("INPUT_TOPIC", "call-segments")
OUTPUT_TOPIC = os.getenv("OUTPUT_TOPIC", "ml-enriched-segments")
DLQ_TOPIC = os.getenv("DLQ_TOPIC", "realtime-ml-dlq")
EMBED_URL = os.getenv("EMBED_URL", "http://embedding-service/embed")
FEATURE_STORE_URL = os.getenv("FEATURE_STORE_URL", "http://feature-store:9000")
TENANT = os.getenv("TENANT", "tenantA")
EMBED_RETRIES = int(os.getenv("EMBED_RETRIES", "3"))
FEATURE_RETRIES = int(os.getenv("FEATURE_RETRIES", "3"))
HTTP_TIMEOUT_SEC = int(os.getenv("HTTP_TIMEOUT_SEC", "20"))
SIM_THRESHOLD = float(os.getenv("SIM_THRESHOLD", "0.48"))
SENTIMENT_MODEL_PATH = os.getenv("SENTIMENT_MODEL_PATH", "models/sentiment_model.joblib")
SERVICE_NAME = "realtime-ml-service"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
