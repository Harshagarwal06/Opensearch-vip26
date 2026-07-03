"""HTTP client for the batch embedding service."""
import requests

from config import EMBED_BATCH_URL, EMBED_RETRIES, HTTP_TIMEOUT_SEC
from utils.retry import retry


def _call(texts):
    """POST a batch of texts to the embedding service and return vectors."""
    res = requests.post(EMBED_BATCH_URL, json={'texts': texts}, timeout=HTTP_TIMEOUT_SEC)
    res.raise_for_status()
    return res.json().get('vectors', [])


def embed_batch(texts):
    """Embed a list of texts, retrying on failure."""
    if not texts:
        return []
    return retry(lambda: _call(texts), retries=EMBED_RETRIES)
