import hashlib
import os
import redis
from dragonfly_schema import Keys, TTL

TENANT = os.getenv("TENANT", "tenanta")
K = Keys(TENANT)

r: redis.Redis | None = None
try:
    r = redis.Redis(host="dragonfly", port=6379, decode_responses=True)
except redis.RedisError:
    pass

def _hash(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def get_cached(text: str):
    if not r or not text:
        return None
    try:
        return r.get(K.intel.label_cache(_hash(text)))
    except redis.RedisError:
        return None

def set_cached(text: str, val: str):
    if not r or not text:
        return
    try:
        r.set(K.intel.label_cache(_hash(text)), val, ex=TTL.LABEL_CACHE)
    except redis.RedisError:
        pass
