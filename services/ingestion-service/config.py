import os
KAFKA_BROKER=os.getenv("KAFKA_BROKER","kafka:9092")
KAFKA_TOPIC=os.getenv("KAFKA_TOPIC","call-transcripts")
PORT=int(os.getenv("PORT","8010"))
SERVICE_NAME="ingestion-service"
LOG_LEVEL=os.getenv("LOG_LEVEL","INFO")
