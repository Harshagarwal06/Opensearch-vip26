"""HTTP client for fetching cluster centroids from the feature store."""
import numpy as np
import urllib.request
import json

from config import FEATURE_RETRIES, FEATURE_STORE_URL, HTTP_TIMEOUT_SEC, TENANT
from utils.retry import retry

from dragonfly_schema import Keys

class _CentroidsState:  # pylint: disable=too-few-public-methods
    """Internal cache for centroids data."""
    value = None


def _fetch():
    """Fetch centroids from the feature store and return as a numpy array."""
    k = Keys(TENANT)
    url = f"{FEATURE_STORE_URL}/feature/{k.fs.centroids()}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as response:
        if response.status != 200:
            raise Exception(f"Failed to fetch centroids: {response.status}")
        data = json.loads(response.read().decode())
        
        if data and isinstance(data, dict) and "value" in data:
            val = data["value"]
        else:
            val = data
            
    return np.array(val) if val else None


def get_centroids(force_refresh=False):
    """Return cached centroids, refreshing from the feature store if needed."""
    if _CentroidsState.value is None or force_refresh:
        _CentroidsState.value = retry(_fetch, retries=FEATURE_RETRIES)
    return _CentroidsState.value
