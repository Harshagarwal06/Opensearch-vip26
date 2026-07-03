"""Environment-driven configuration for the monitoring-service."""
import os

PORT = int(os.getenv("PORT", "8020"))
SERVICE_NAME = "analytics-monitoring-service"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
