
import redis.asyncio as redis
import json
from config import settings
from consistent_hash import ConsistentHashRing

class AsyncShardedClient:
    def __init__(self):
        self.nodes = settings.get_nodes()
        self.clients = {n: redis.Redis(host=n[0], port=int(n[1]), decode_responses=True) for n in self.nodes}
        self.ring = ConsistentHashRing(self.nodes)

    def _get_client(self, key):
        node = self.ring.get_node(key)
        return self.clients[node]

    async def set(self, key, value, ttl=None):
        client = self._get_client(key)
        await client.set(key, json.dumps(value), ex=ttl)

    async def get(self, key):
        client = self._get_client(key)
        val = await client.get(key)
        return json.loads(val) if val else None

    async def get_many(self, keys):
        return {k: await self.get(k) for k in keys}
