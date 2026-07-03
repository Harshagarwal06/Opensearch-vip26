"""LLM service: batches Kafka messages and processes them through the LLM pipeline."""
import time

from kafka_layer.consumer import create_consumer
from kafka_layer.producer import send, send_dlq
from processor.batch_processor import process_batch
from config import OUTPUT_TOPIC, BATCH_SIZE, FLUSH_INTERVAL
from utils.logger import get_logger

logger = get_logger()  # pylint: disable=invalid-name


def main():
    """Start the LLM batch-processing consumer loop."""
    consumer = create_consumer()
    batch = []
    last_flush = time.time()
    
    while True:
        # poll for messages with a timeout to prevent hanging
        msg_pack = consumer.poll(timeout_ms=1000)
        for tp, messages in msg_pack.items():
            for msg in messages:
                batch.append(msg.value)
        
        # Check if we should flush
        if len(batch) >= BATCH_SIZE or (len(batch) > 0 and (time.time() - last_flush) >= FLUSH_INTERVAL):
            try:
                results = process_batch(batch)
                for r in results:
                    send(OUTPUT_TOPIC, r)
                logger.info("llm_batch_processed", extra={"event": "llm_batch_processed"})
            except Exception as e:  # pylint: disable=broad-exception-caught
                logger.error("batch_failed: %s", e, extra={"event": "batch_failed"})
                for b in batch:
                    send_dlq(b)
            batch = []
            last_flush = time.time()


if __name__ == "__main__":
    main()
