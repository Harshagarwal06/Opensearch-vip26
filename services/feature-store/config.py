"""Settings and environment configuration for the feature-store service."""
import os


class Settings:  # pylint: disable=too-few-public-methods
    """Application settings loaded from environment variables."""

    REDIS_NODES = os.getenv("REDIS_NODES", "localhost:6379,localhost:6380")
    KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "localhost:9092")
    DEFAULT_TTL = int(os.getenv("DEFAULT_TTL", "300"))

    def get_nodes(self):
        """Parse REDIS_NODES into a list of (host, port) tuples."""
        return [tuple(node.split(":")) for node in self.REDIS_NODES.split(",")]


settings = Settings()
