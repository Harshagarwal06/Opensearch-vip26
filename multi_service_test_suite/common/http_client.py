from typing import Any, Dict, Optional
import requests
from common.config import settings
from common.tracing import make_traceparent

class ServiceClient:
    def __init__(self, base_url: str, service_name: str):
        self.base_url = base_url.rstrip("/")
        self.service_name = service_name

    def headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        h = {
            "Authorization": f"Bearer {settings.auth_token}",
            "Content-Type": "application/json",
            "traceparent": make_traceparent(),
            "x-test-service": self.service_name,
        }
        if extra:
            h.update(extra)
        return h

    def get(self, path: str, **kwargs: Any) -> requests.Response:
        return requests.get(
            f"{self.base_url}{path}",
            headers=self.headers(kwargs.pop("headers", None)),
            timeout=settings.request_timeout_seconds,
            **kwargs,
        )

    def post(self, path: str, json: Optional[Dict[str, Any]] = None, **kwargs: Any) -> requests.Response:
        return requests.post(
            f"{self.base_url}{path}",
            json=json,
            headers=self.headers(kwargs.pop("headers", None)),
            timeout=settings.request_timeout_seconds,
            **kwargs,
        )
