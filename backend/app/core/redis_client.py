import time
from typing import Any

import redis

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class ResilientCache:
    """Redis-backed cache & sliding-window rate limiter with in-memory fallback for degraded mode."""

    def __init__(self) -> None:
        self._client: redis.Redis | None = None
        self._memory_kv: dict[str, tuple[str, float]] = {}
        self._memory_rate: dict[str, list[float]] = {}

    def _get_client(self) -> redis.Redis | None:
        if self._client is None:
            settings = get_settings()
            try:
                client = redis.Redis.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1.5,
                    socket_timeout=1.5,
                )
                client.ping()
                self._client = client
            except Exception as exc:
                logger.warning("Redis unavailable, using in-memory fallback: %s", exc)
                return None
        return self._client

    def ping(self) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            return bool(client.ping())
        except Exception:
            self._client = None
            return False

    def get(self, key: str) -> str | None:
        client = self._get_client()
        if client is not None:
            try:
                return client.get(key)
            except Exception:
                self._client = None
        entry = self._memory_kv.get(key)
        if not entry:
            return None
        value, expires_at = entry
        if expires_at and time.time() > expires_at:
            self._memory_kv.pop(key, None)
            return None
        return value

    def set(self, key: str, value: str, ttl_seconds: int = 300) -> None:
        client = self._get_client()
        if client is not None:
            try:
                client.setex(key, ttl_seconds, value)
                return
            except Exception:
                self._client = None
        expires_at = time.time() + ttl_seconds if ttl_seconds > 0 else 0
        self._memory_kv[key] = (value, expires_at)

    def delete_pattern(self, prefix: str) -> None:
        client = self._get_client()
        if client is not None:
            try:
                keys = list(client.scan_iter(match=f"{prefix}*"))
                if keys:
                    client.delete(*keys)
            except Exception:
                self._client = None
        for key in list(self._memory_kv.keys()):
            if key.startswith(prefix):
                self._memory_kv.pop(key, None)

    def allow_request(self, key: str, max_requests: int = 60, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.time()
        client = self._get_client()
        if client is not None:
            try:
                pipe = client.pipeline()
                pipe.zremrangebyscore(key, 0, now - window_seconds)
                pipe.zcard(key)
                pipe.zadd(key, {f"{now}": now})
                pipe.expire(key, window_seconds)
                _, current_count, _, _ = pipe.execute()
                allowed = int(current_count) < max_requests
                remaining = max(0, max_requests - int(current_count) - (1 if allowed else 0))
                return allowed, remaining
            except Exception:
                self._client = None

        hits = [t for t in self._memory_rate.get(key, []) if t > now - window_seconds]
        allowed = len(hits) < max_requests
        if allowed:
            hits.append(now)
        self._memory_rate[key] = hits
        return allowed, max(0, max_requests - len(hits))


cache_client = ResilientCache()


def reset_cache_for_tests() -> None:
    cache_client._memory_kv.clear()
    cache_client._memory_rate.clear()


def get_redis_status() -> dict[str, Any]:
    ok = cache_client.ping()
    return {"connected": ok, "mode": "redis" if ok else "in-memory-fallback"}
