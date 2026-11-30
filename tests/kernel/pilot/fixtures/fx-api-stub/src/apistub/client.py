"""Retrying client helper."""

import time

MAX_RETRIES = 3
BACKOFF_SECONDS = 0.5


def call_with_retry(fn, sleep=time.sleep):
    for attempt in range(MAX_RETRIES + 1):
        try:
            return fn()
        except ConnectionError:
            if attempt == MAX_RETRIES:
                raise
            sleep(BACKOFF_SECONDS * 2**attempt)
