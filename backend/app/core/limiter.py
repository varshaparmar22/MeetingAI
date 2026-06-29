import os

from slowapi import Limiter
from slowapi.util import get_remote_address


class _TestingLimiter(Limiter):
    """Drop-in Limiter whose @limit() decorator is a no-op — used when TESTING=true."""

    def limit(self, *args, **kwargs):
        def decorator(func):
            return func
        return decorator


if os.getenv("TESTING", "false").lower() == "true":
    # Decorators are applied at import time, so we swap in the no-op subclass
    # before auth.py / meetings.py are imported.  This avoids 429s in tests.
    limiter = _TestingLimiter(key_func=get_remote_address)
else:
    # For multi-instance production, swap MemoryStorage for RedisStorage
    # (from limits.storage) so limits are shared across instances.
    limiter = Limiter(key_func=get_remote_address)
