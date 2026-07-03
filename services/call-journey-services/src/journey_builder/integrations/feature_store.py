import logging
import httpx

from journey_builder.config import settings
from observability.async_tracing import async_span
from observability.http_propagation import build_outgoing_headers

log = logging.getLogger(__name__)


class FeatureStoreClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = base_url or settings.feature_store_url

    async def put(self, tenant_id: str, key: str, value: dict, ttl: int | None = None) -> None:
        async with async_span("feature_store.put", tenant_id=tenant_id, key=key):
            payload = {"tenant_id": tenant_id, "key": key, "value": value, "ttl": ttl}
            try:
                async with httpx.AsyncClient(timeout=1.5) as client:
                    await client.post(f"{self.base_url}/cache", json=payload, headers=build_outgoing_headers())
            except Exception as exc:
                log.warning("feature_store_put_failed", extra={"error": str(exc), "tenant_id": tenant_id, "key": key})

    async def get(self, tenant_id: str, key: str):
        async with async_span("feature_store.get", tenant_id=tenant_id, key=key):
            try:
                async with httpx.AsyncClient(timeout=1.5) as client:
                    res = await client.get(f"{self.base_url}/cache/{tenant_id}/{key}", headers=build_outgoing_headers())
                    if res.status_code == 200:
                        return res.json().get("value")
            except Exception as exc:
                log.warning("feature_store_get_failed", extra={"error": str(exc), "tenant_id": tenant_id, "key": key})
            return None
