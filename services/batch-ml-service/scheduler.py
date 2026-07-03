import time
import logging
from batch_job import main

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("BatchScheduler")

if __name__ == "__main__":
    logger.info("Starting Nightly Batch ML Scheduler...")
    while True:
        try:
            logger.info("Triggering Batch ML Job...")
            main()
        except Exception as e:
            logger.error(f"Batch ML Job failed: {e}")
            
        logger.info("Batch job finished. Sleeping for 24 hours...")
        # Sleep for 24 hours (86400 seconds)
        time.sleep(86400)
