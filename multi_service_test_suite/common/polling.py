import time
from typing import Callable, Any

class PollTimeoutError(TimeoutError):
    pass

def poll_until(fn: Callable[[], Any], predicate: Callable[[Any], bool], timeout_seconds: int = 30, interval_seconds: float = 1.0) -> Any:
    deadline = time.time() + timeout_seconds
    last_value = None
    while time.time() < deadline:
        last_value = fn()
        if predicate(last_value):
            return last_value
        time.sleep(interval_seconds)
    raise PollTimeoutError(f"condition not met within {timeout_seconds}s; last_value={last_value}")
