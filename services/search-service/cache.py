"""DragonflyDB / Redis query-result cache for the search-service.

Key pattern mirrors the existing Dragonfly schema (Keys.Gw.response_cache):
    {TENANT_ID}:gw:cache:{sha256_prefix}

DragonflyDB is 100% Redis-protocol compatible so the ``redis`` asyncio client
works without any driver changes.  All operations are non-fatal: cache errors
are swallowed so the search API never degrades due to cache unavailability.

Configuration env vars
-----------------------
DRAGONFLY_HOST       – hostname of the DragonflyDB / Redis instance (default: dragonfly)
DRAGONFLY_PORT       – port (default: 6379)
DRAGONFLY_PASSWORD   – password (default: empty)
SEARCH_CACHE_TTL     – TTL in seconds for cached search results (default: 300)
TENANT_ID            – tenant namespace used in key prefix (default: default)
"""
import hashlib
import json
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

DRAGONFLY_HOST     = os.getenv("DRAGONFLY_HOST", "dragonfly")
DRAGONFLY_PORT     = int(os.getenv("DRAGONFLY_PORT", "6379"))
DRAGONFLY_PASSWORD = os.getenv("DRAGONFLY_PASSWORD") or None
SEARCH_CACHE_TTL   = int(os.getenv("SEARCH_CACHE_TTL", "300"))
TENANT_ID          = os.getenv("TENANT_ID", "default")

try:
    import redis.asyncio as aioredis  # redis>=5.x includes asyncio support
    _redis_available = True
except ImportError:
    aioredis = None  # type: ignore[assignment]
    _redis_available = False
    logger.warning("[search-cache] 'redis' package not installed — query cache disabled")

_state: dict = {"client": None}


async def _get_client():
    """Return (or lazily create) the shared async DragonflyDB client."""
    if _state["client"] is not None:
        return _state["client"]
    if not _redis_available:
        return None
    try:
        _state["client"] = aioredis.Redis(  # type: ignore[union-attr]
            host=DRAGONFLY_HOST,
            port=DRAGONFLY_PORT,
            password=DRAGONFLY_PASSWORD,
            decode_responses=True,
            socket_timeout=1.0,
            socket_connect_timeout=1.0,
        )
        logger.info(
            "[search-cache] DragonflyDB client ready → %s:%s  TTL=%ds",
            DRAGONFLY_HOST, DRAGONFLY_PORT, SEARCH_CACHE_TTL,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning("[search-cache] DragonflyDB unavailable (non-fatal): %s", exc)
    return _state["client"]


def _cache_key(req_dict: dict) -> str:
    """Deterministic Redis key from the serialised request dict."""
    payload = json.dumps(req_dict, sort_keys=True, default=str)
    digest  = hashlib.sha256(payload.encode()).hexdigest()[:24]
    return f"{TENANT_ID}:gw:cache:{digest}"


async def cache_get(req_dict: dict) -> Optional[dict]:
    """Return a cached search response or ``None`` on miss / error."""
    client = await _get_client()
    if client is None:
        return None
    try:
        raw = await client.get(_cache_key(req_dict))  # type: ignore[union-attr]
        if raw:
            logger.debug("[search-cache] HIT  %s", _cache_key(req_dict))
            return json.loads(raw)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.debug("[search-cache] GET error (non-fatal): %s", exc)
    return None


async def cache_set(req_dict: dict, result: dict) -> None:
    """Persist a search response to cache with TTL.  Errors are swallowed."""
    client = await _get_client()
    if client is None:
        return
    try:
        await client.setex(  # type: ignore[union-attr]
            _cache_key(req_dict),
            SEARCH_CACHE_TTL,
            json.dumps(result, default=str),
        )
        logger.debug("[search-cache] SET  %s  ttl=%ds", _cache_key(req_dict), SEARCH_CACHE_TTL)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.debug("[search-cache] SET error (non-fatal): %s", exc)

async def cache_clear() -> None:
    """Clear all cached search responses for the tenant."""
    client = await _get_client()
    if client is None:
        return
    try:
        keys = await client.keys(f"{TENANT_ID}:gw:cache:*")
        if keys:
            await client.delete(*keys)
        logger.info("[search-cache] Cleared %d cache keys", len(keys))
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.debug("[search-cache] CLEAR error (non-fatal): %s", exc)
