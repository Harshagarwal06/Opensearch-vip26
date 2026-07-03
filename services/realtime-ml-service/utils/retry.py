"""Retry utility with exponential back-off."""
import time


def retry(fn, retries=3, base_delay=0.5, exceptions=(Exception,)):
    """Call *fn* up to *retries* times, sleeping with exponential back-off on failure."""
    last_exc = None
    for attempt in range(retries):
        try:
            return fn()
        except exceptions as exc:
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(base_delay * (2 ** attempt))
    raise last_exc
