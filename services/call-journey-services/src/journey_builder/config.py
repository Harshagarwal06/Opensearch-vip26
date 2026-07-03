from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    service_name: str = os.getenv("SERVICE_NAME", "journey-builder-service")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    llm_max_rate: float = float(os.getenv("LLM_MAX_RATE", "0.05"))
    llm_confidence_threshold: float = float(os.getenv("LLM_CONFIDENCE_THRESHOLD", "0.72"))
    kafka_bootstrap: str = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")
    kafka_input_topic: str = os.getenv("KAFKA_INPUT_TOPIC", "ml-enriched-segments")
    kafka_output_topic: str = os.getenv("KAFKA_OUTPUT_TOPIC", "journey-events")
    kafka_llm_audit_topic: str = os.getenv("KAFKA_LLM_AUDIT_TOPIC", "journey-llm-audit")
    kafka_review_topic: str = os.getenv("KAFKA_REVIEW_TOPIC", "journey-review-needed")
    feature_store_url: str = os.getenv("FEATURE_STORE_URL", "http://feature-store:8000")
    opensearch_url: str = os.getenv("OPENSEARCH_URL", "http://opensearch:9200")
    opensearch_index: str = os.getenv("OPENSEARCH_INDEX", "journey-events-v1")


settings = Settings()
