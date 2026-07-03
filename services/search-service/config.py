"""Environment-driven configuration for the search-service."""
import os

PORT = int(os.getenv("PORT", "8030"))
SERVICE_NAME = os.getenv("SERVICE_NAME", "search-service")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
