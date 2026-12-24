"""Optional Redis cache provider for JSON-serializable results."""

import json
import logging
import time
from math import ceil

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RedisCache:
    """Pass as cache_handler. Use a distinct prefix per application and environment."""

    def __init__(self, client: Redis, *, prefix: str):
        if not prefix.strip():
            raise ValueError("Redis cache prefix must not be empty")
        self.client = client
        self.prefix = prefix

    def __call__(self):
        return self

    def get(self, key):
        try:
            raw = self.client.get(f"{self.prefix}:{key}")
            if raw is None:
                return None
            result = json.loads(raw)
            if (
                not isinstance(result, dict)
                or result.get("checker") != key
                or not isinstance(result.get("passed"), bool)
                or "output" not in result
                or not all(
                    isinstance(result.get(field), (float, int))
                    for field in ("timestamp", "expires", "duration_ms")
                )
            ):
                raise ValueError("Invalid cached check")
            return result
        except (RedisError, ValueError):
            logger.warning("Redis health check cache miss after read error")
            return None

    def __setitem__(self, key, result):
        ttl = ceil((result["expires"] - time.time()) * 1000)
        if ttl <= 0:
            return
        try:
            self.client.set(f"{self.prefix}:{key}", json.dumps(result), px=ttl)
        except (RedisError, TypeError, ValueError):
            logger.warning("Redis health check cache write failed")
