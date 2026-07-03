"""Environment-driven configuration for the segmentation service."""
import os
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "kafka:9092")
INPUT_TOPIC = os.getenv("INPUT_TOPIC", "call-transcripts")
OUTPUT_TOPIC = os.getenv("OUTPUT_TOPIC", "call-segments")
DLQ_TOPIC = os.getenv("DLQ_TOPIC", "segmentation-dlq")
EMBED_BATCH_URL = os.getenv("EMBED_BATCH_URL", "http://embedding-service/embed/batch")
LLM_REFINE_URL = os.getenv("LLM_REFINE_URL", "http://llm-service:8001/refine")
ENABLE_LLM_REFINEMENT = os.getenv("ENABLE_LLM_REFINEMENT", "false").lower() == "true"
WINDOW_SIZE = int(os.getenv("WINDOW_SIZE", "3"))
WINDOW_STRIDE = int(os.getenv("WINDOW_STRIDE", "2"))
MIN_TEXT_LEN = int(os.getenv("MIN_TEXT_LEN", "10"))
SIM_THRESHOLD = float(os.getenv("SIM_THRESHOLD", "0.75"))
BORDERLINE_SIM_LOW = float(os.getenv("BORDERLINE_SIM_LOW", "0.72"))
BORDERLINE_SIM_HIGH = float(os.getenv("BORDERLINE_SIM_HIGH", "0.82"))
SEGMENT_CONF_THRESHOLD = float(os.getenv("SEGMENT_CONF_THRESHOLD", "0.62"))
INTENT_BOUNDARY_THRESHOLD = float(os.getenv("INTENT_BOUNDARY_THRESHOLD", "0.70"))
MAX_LLM_BATCH_SIZE = int(os.getenv("MAX_LLM_BATCH_SIZE", "12"))
EMBED_RETRIES = int(os.getenv("EMBED_RETRIES", "3"))
LLM_RETRIES = int(os.getenv("LLM_RETRIES", "3"))
HTTP_TIMEOUT_SEC = int(os.getenv("HTTP_TIMEOUT_SEC", "30"))
INTENT_MODEL_PATH = os.getenv("INTENT_MODEL_PATH", "models/intent_model.joblib")
SERVICE_NAME = "segmentation-service"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
