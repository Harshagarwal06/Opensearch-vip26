"""HTTP client for the single-text embedding service."""
import requests
from config import EMBED_URL, HTTP_TIMEOUT_SEC, EMBED_RETRIES
from utils.retry import retry

_cache = {}


def _call(text):
    """POST text to the embedding service and return the vector."""
    res = requests.post(EMBED_URL, json={'text': text}, timeout=HTTP_TIMEOUT_SEC)
    res.raise_for_status()
    return res.json().get('vector')


def embed(text):
    """Embed *text*, using a local cache to avoid redundant HTTP calls."""
    if text in _cache:
        return _cache[text]
    vec = retry(lambda: _call(text), retries=EMBED_RETRIES)
    _cache[text] = vec
    return vec
