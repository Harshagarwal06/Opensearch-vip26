import logging
import httpx

from journey_builder.config import settings
from observability.async_tracing import async_span
from observability.http_propagation import build_outgoing_headers

log = logging.getLogger(__name__)


class OpenSearchClient:
    def __init__(self, base_url: str | None = None, index: str | None = None):
        self.base_url = base_url or settings.opensearch_url
        self.index = index or settings.opensearch_index

    async def index_event(self, doc: dict) -> None:
        async with async_span("opensearch.index_event", index=self.index):
            try:
                async with httpx.AsyncClient(timeout=2.0) as client:
                    await client.post(f"{self.base_url}/{self.index}/_doc", json=doc, headers=build_outgoing_headers())
            except Exception as exc:
                log.warning("opensearch_index_failed", extra={"error": str(exc), "index": self.index})

    async def search_stage_patterns(self, tenant_id: str, vector: list[float], top_k: int = 3) -> list[dict]:
        async with async_span("opensearch.search_stage_patterns", tenant_id=tenant_id, top_k=top_k):
            return []
