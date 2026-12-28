"""MediNexus AI API v2 - In-Memory Sliding Window Rate Limiting.

Provides thread-safe in-memory rate limiting with accurate Retry-After calculation
and standardized HTTP 429 error generation.
"""

from collections import defaultdict
import logging
import math
import threading
import time
import uuid

from fastapi import HTTPException, status

from app.core.config import get_settings
from app.core.metrics import metrics
from app.core.redis_manager import redis_manager

log = logging.getLogger("medinexus.rate_limit")


class SlidingWindowRateLimiter:
    """Thread-safe sliding window rate limiter tracking request timestamps."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # key -> list of float timestamps
        self._requests: dict[str, list[float]] = defaultdict(list)

    def _get_redis_client(self):
        settings = get_settings()
        fail_closed = bool(settings.RATE_LIMIT_FAIL_CLOSED or settings.is_production_environment)
        if settings.RATE_LIMIT_BACKEND != "redis":
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Distributed Redis rate limiter is required in production",
                )
            return None, False
        redis_url = (settings.REDIS_URL or "").strip()
        if not redis_url:
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Distributed rate limiter is not configured",
                )
            return None, False
        try:
            client = redis_manager.get_sync_client()
            if client is None:
                raise RuntimeError("Pooled Redis client unavailable")
            return client, fail_closed
        except Exception:
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Distributed rate-limit backend unavailable",
                ) from None
            log.warning("Redis rate limiter unavailable; falling back to in-memory sliding window")
            return None, False

    def _is_allowed_redis(
        self,
        client,
        key: str,
        limit: int,
        window_seconds: int,
        dedup_token: str | None = None,
    ) -> tuple[bool, int]:
        now = time.time()
        window_start = now - window_seconds
        redis_key = f"medinexus:rl:{key}"

        if dedup_token:
            dedup_key = f"medinexus:rl:dedup:{key}:{dedup_token}"
            if client.exists(dedup_key):
                return True, 0

        pipe = client.pipeline()
        pipe.zremrangebyscore(redis_key, "-inf", window_start)
        pipe.zcard(redis_key)
        _, current_count = pipe.execute()

        if int(current_count) >= limit:
            oldest = client.zrange(redis_key, 0, 0, withscores=True)
            oldest_ts = float(oldest[0][1]) if oldest else now
            remaining = oldest_ts + window_seconds - now
            retry_after = max(1, min(window_seconds, math.ceil(remaining)))
            metrics.record_rate_limit_event()
            return False, retry_after

        member = f"{now:.6f}:{uuid.uuid4().hex[:8]}"
        pipe2 = client.pipeline()
        pipe2.zadd(redis_key, {member: now})
        pipe2.expire(redis_key, window_seconds + 5)
        if dedup_token:
            pipe2.setex(f"medinexus:rl:dedup:{key}:{dedup_token}", max(window_seconds, 60), "1")
        pipe2.execute()
        return True, 0

    def is_allowed(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        dedup_token: str | None = None,
    ) -> tuple[bool, int]:
        """Check whether a request under `key` is allowed within `window_seconds`.

        Uses Redis sorted sets when explicitly configured via RATE_LIMIT_BACKEND=redis;
        otherwise falls back to in-process thread-safe memory windows.
        """
        redis_client, fail_closed = self._get_redis_client()
        if redis_client is not None:
            try:
                return self._is_allowed_redis(
                    redis_client, key, limit, window_seconds, dedup_token=dedup_token
                )
            except Exception:
                if fail_closed:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Distributed rate-limit backend unavailable",
                    ) from None
                log.warning("Redis rate limiter query failed; falling back to in-memory sliding window")

        now = time.time()
        window_start = now - window_seconds

        with self._lock:
            seen_tokens = getattr(self, "_seen_tokens", None)
            if seen_tokens is None:
                seen_tokens = {}
                self._seen_tokens = seen_tokens

            # Prune stale dedup markers (> window_seconds old)
            if dedup_token:
                marker = (key, dedup_token)
                prev_ts = seen_tokens.get(marker)
                if prev_ts is not None and prev_ts > window_start:
                    return True, 0
                if len(seen_tokens) > 10000:
                    cutoff = now - 300
                    for k, ts in list(seen_tokens.items()):
                        if ts <= cutoff:
                            seen_tokens.pop(k, None)

            timestamps = self._requests[key]
            # Prune expired timestamps
            valid_timestamps = [ts for ts in timestamps if ts > window_start]

            if len(valid_timestamps) >= limit:
                # Oldest valid timestamp in window
                oldest_in_window = valid_timestamps[0]
                remaining = oldest_in_window + window_seconds - now
                retry_after = max(1, min(window_seconds, math.ceil(remaining)))
                self._requests[key] = valid_timestamps
                metrics.record_rate_limit_event()
                return False, retry_after

            # Record this request
            valid_timestamps.append(now)
            self._requests[key] = valid_timestamps
            if dedup_token:
                seen_tokens[(key, dedup_token)] = now
            return True, 0

    def enforce(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        dedup_token: str | None = None,
    ) -> None:
        """Enforce rate limit, raising HTTP 429 with Retry-After header if exceeded."""
        allowed, retry_after = self.is_allowed(
            key, limit, window_seconds, dedup_token=dedup_token
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Please wait {retry_after} seconds before retrying.",
                headers={"Retry-After": str(retry_after)},
            )

    def clear(self, key: str) -> None:
        """Clear rate-limit history for a single key (e.g., after successful authentication)."""
        with self._lock:
            self._requests.pop(key, None)
        redis_client, fail_closed = self._get_redis_client()
        if redis_client is not None:
            try:
                redis_client.delete(f"medinexus:rl:{key}")
            except Exception:
                if fail_closed:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Distributed rate-limit backend unavailable",
                    ) from None
                log.warning("Redis rate limiter clear failed; in-memory bucket cleared")

    def reset(self) -> None:
        """Reset all tracked keys for test isolation."""
        with self._lock:
            self._requests.clear()
            if hasattr(self, "_seen_tokens"):
                self._seen_tokens.clear()

    def _get_async_redis_client(self):
        settings = get_settings()
        fail_closed = bool(settings.RATE_LIMIT_FAIL_CLOSED or settings.is_production_environment)
        if settings.RATE_LIMIT_BACKEND != "redis":
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Distributed Redis rate limiter is required in production",
                )
            return None, False
        redis_url = (settings.REDIS_URL or "").strip()
        if not redis_url:
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Distributed rate limiter is not configured",
                )
            return None, False
        try:
            import redis.asyncio as aioredis  # type: ignore[import-untyped]

            return aioredis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1.5, socket_timeout=1.5), fail_closed
        except Exception:
            if fail_closed:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Distributed rate-limit backend unavailable",
                ) from None
            log.warning("Async Redis rate limiter unavailable; falling back to in-memory sliding window")
            return None, False

    async def is_allowed_async(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        dedup_token: str | None = None,
    ) -> tuple[bool, int]:
        """Non-blocking async sliding-window check using redis.asyncio when RATE_LIMIT_BACKEND=redis."""
        redis_client, fail_closed = self._get_async_redis_client()
        if redis_client is not None:
            try:
                now = time.time()
                window_start = now - window_seconds
                redis_key = f"medinexus:rl:{key}"

                if dedup_token:
                    dedup_key = f"medinexus:rl:dedup:{key}:{dedup_token}"
                    if await redis_client.exists(dedup_key):
                        return True, 0

                pipe = redis_client.pipeline()
                pipe.zremrangebyscore(redis_key, "-inf", window_start)
                pipe.zcard(redis_key)
                _, current_count = await pipe.execute()

                if int(current_count) >= limit:
                    oldest = await redis_client.zrange(redis_key, 0, 0, withscores=True)
                    oldest_ts = float(oldest[0][1]) if oldest else now
                    remaining = oldest_ts + window_seconds - now
                    retry_after = max(1, min(window_seconds, math.ceil(remaining)))
                    metrics.record_rate_limit_event()
                    return False, retry_after

                member = f"{now:.6f}:{uuid.uuid4().hex[:8]}"
                pipe2 = redis_client.pipeline()
                pipe2.zadd(redis_key, {member: now})
                pipe2.expire(redis_key, window_seconds + 5)
                if dedup_token:
                    pipe2.setex(f"medinexus:rl:dedup:{key}:{dedup_token}", max(window_seconds, 60), "1")
                await pipe2.execute()
                return True, 0
            except Exception:
                if fail_closed:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Distributed rate-limit backend unavailable",
                    ) from None
                log.warning("Async Redis rate limiter query failed; falling back to in-memory sliding window")
            finally:
                try:
                    await redis_client.aclose()
                except Exception:
                    pass

        return self.is_allowed(key, limit, window_seconds, dedup_token=dedup_token)

    async def enforce_async(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        dedup_token: str | None = None,
    ) -> None:
        """Async version of enforce() using non-blocking Redis operations."""
        allowed, retry_after = await self.is_allowed_async(
            key, limit, window_seconds, dedup_token=dedup_token
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Please wait {retry_after} seconds before retrying.",
                headers={"Retry-After": str(retry_after)},
            )

    async def clear_async(self, key: str) -> None:
        """Async version of clear() without blocking the FastAPI event loop."""
        with self._lock:
            self._requests.pop(key, None)
        redis_client, fail_closed = self._get_async_redis_client()
        if redis_client is not None:
            try:
                await redis_client.delete(f"medinexus:rl:{key}")
            except Exception:
                if fail_closed:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Distributed rate-limit backend unavailable",
                    ) from None
                log.warning("Async Redis rate limiter clear failed; in-memory bucket cleared")
            finally:
                try:
                    await redis_client.aclose()
                except Exception:
                    pass


# Global rate limiter singleton
rate_limiter = SlidingWindowRateLimiter()
