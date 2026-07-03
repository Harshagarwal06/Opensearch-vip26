import time
import pytest
from common.config import load_service_urls
from common.http_client import ServiceClient

@pytest.fixture(scope="session")
def service_urls():
    return load_service_urls()

@pytest.fixture(scope="session")
def clients(service_urls):
    return {name: ServiceClient(url, name) for name, url in service_urls.items()}

def wait_for_health(client: ServiceClient, path: str, timeout: int = 30) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            r = client.get(path)
            if r.status_code == 200:
                return
            last = r.text
        except Exception as exc:
            last = str(exc)
        time.sleep(1)
    raise RuntimeError(f"Service not healthy: {client.service_name}, last={last}")

@pytest.fixture(scope="session", autouse=True)
def ensure_mocks_or_services_ready(clients):
    health_paths = {
        "api_gateway": "/gateway/health",
        "feature_store": "/feature-store/health",
        "intelligence_service": "/intelligence/health",
        "llm_service": "/llm/health",
        "analytics_monitoring_service": "/analytics/health",
        "ingestion_service": "/ingestion/health",
        "realtime_ml_service": "/realtime-ml/health",
        "segmentation_service": "/segmentation/health",
    }
    for name, path in health_paths.items():
        wait_for_health(clients[name], path)
