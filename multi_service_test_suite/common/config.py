import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict
import yaml

ROOT = Path(__file__).resolve().parents[1]

@dataclass(frozen=True)
class TestSettings:
    auth_token: str = os.getenv("AUTH_TOKEN", "test-token")
    request_timeout_seconds: int = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "10"))
    poll_timeout_seconds: int = int(os.getenv("POLL_TIMEOUT_SECONDS", "30"))

settings = TestSettings()

def load_service_urls() -> Dict[str, str]:
    cfg_path = ROOT / "config" / "services.yaml"
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    urls: Dict[str, str] = {}
    for name, meta in data["services"].items():
        urls[name] = os.getenv(meta["env"], meta["default_url"]).rstrip("/")
    return urls
