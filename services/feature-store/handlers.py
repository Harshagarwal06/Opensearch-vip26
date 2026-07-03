
from async_client import AsyncShardedClient

client = AsyncShardedClient()

async def save_feature(key, value):
    await client.set(key, value)

async def get_feature(key):
    return await client.get(key)
