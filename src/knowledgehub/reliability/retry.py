import time
from functools import wraps

from google.api_core.exceptions import (
    DeadlineExceeded,
    ResourceExhausted,
    ServiceUnavailable,
    InternalServerError,
)


TRANSIENT_ERRORS = (
    TimeoutError,
    ConnectionError,
    DeadlineExceeded,
    ResourceExhausted,
    ServiceUnavailable,
    InternalServerError,
)


def retry_on_failure(max_retries=2, delay=1):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)

                except TRANSIENT_ERRORS:
                    if attempt == max_retries:
                        raise

                    time.sleep(delay * (2 ** attempt))

        return wrapper

    return decorator