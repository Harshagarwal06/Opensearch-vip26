
import json
from aiokafka import AIOKafkaProducer
from com.verint.analytics.feature_store.config import settings

class KafkaProducerClient:
    def __init__(self):
        self.producer = AIOKafkaProducer(bootstrap_servers=settings.KAFKA_BOOTSTRAP)

    async def start(self):
        await self.producer.start()

    async def stop(self):
        await self.producer.stop()

    async def send(self, topic, data):
        await self.producer.send_and_wait(topic, json.dumps(data).encode())
