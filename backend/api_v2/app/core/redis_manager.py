"""MediNexus AI API v2 - Pooled Redis Manager & Distributed Cache.

Provides singleton connection pooling for Redis (sync & async) with safe reuse,
distributed cache read/write/prefix invalidation, and honest probe health checks.
Redis remains optional in local development unless explicitly configured, while
production fail-closed policies remain intact.
"""

from datetime import datetime, timezone
import json
import logging
import threading
import time
from typing import Any

from app.core.config import get_settings

log = logging.getLogger("medinexus.redis")


class RedisManager:
    """Thread-safe connection-pooled Redis manager supporting rate limiting & cache invalidation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sync_pool: Any = None
        self._sync_url: str | None = None
        self._async_pool: Any = None
        self._async_url: str | None = None
        self._memory_cache: dict[str, tuple[float, Any]] = {}

    def _prefix(self) -> str:
        return (get_settings().REDIS_KEY_PREFIX or "medinexus:").strip()

    def reset(self) -> None:
        """Close pooled connections and clear local cache (primarily for tests/config switches)."""
        with self._lock:
            if self._sync_pool is not None:
                try:
                    self._sync_pool.disconnect()
                except Exception:
                    pass
                self._sync_pool = None
                self._sync_url = None
            if self._async_pool is not None:
                self._async_pool = None
                self._async_url = None
            self._memory_cache.clear()

    def get_sync_client(self):
        """Return a pooled synchronous Redis client if REDIS_URL is configured, else None."""
        settings = get_settings()
        redis_url = (settings.REDIS_URL or "").strip()
        if not redis_url:
            return None

        try:
            import redis  # type: ignore[import-untyped]
        except ImportError:
            log.warning("redis package unavailable; sync Redis client disabled")
            return None

        with self._lock:
            if self._sync_pool is None or self._sync_url != redis_url:
                if self._sync_pool is not None:
                    try:
                        self._sync_pool.disconnect()
                    except Exception:
                        pass
                timeout = float(getattr(settings, "REDIS_SOCKET_TIMEOUT", 2.0) or 2.0)
                max_conns = int(getattr(settings, "REDIS_MAX_CONNECTIONS", 50) or 50)
                self._sync_pool = redis.ConnectionPool.from_url(
                    redis_url,
                    decode_responses=True,
                    max_connections=max_conns,
                    socket_connect_timeout=timeout,
                    socket_timeout=timeout,
                    retry_on_timeout=True,
                    health_check_interval=30,
                )
                self._sync_url = redis_url

            return redis.Redis(connection_pool=self._sync_pool)

    async def get_async_client(self):
        """Return a pooled async Redis client if REDIS_URL is configured, else None."""
        settings = get_settings()
        redis_url = (settings.REDIS_URL or "").strip()
        if not redis_url:
            return None

        try:
            import redis.asyncio as aioredis  # type: ignore[import-untyped]
        except ImportError:
            return None

        with self._lock:
            if self._async_pool is None or self._async_url != redis_url:
                timeout = float(getattr(settings, "REDIS_SOCKET_TIMEOUT", 2.0) or 2.0)
                max_conns = int(getattr(settings, "REDIS_MAX_CONNECTIONS", 50) or 50)
                self._async_pool = aioredis.ConnectionPool.from_url(
                    redis_url,
                    decode_responses=True,
                    max_connections=max_conns,
                    socket_connect_timeout=timeout,
                    socket_timeout=timeout,
                )
                self._async_url = redis_url

            return aioredis.Redis(connection_pool=self._async_pool)

    def pool_stats(self) -> dict[str, Any]:
        """Return non-sensitive connection pool statistics (never exposes REDIS_URL credentials)."""
        settings = get_settings()
        configured = bool((settings.REDIS_URL or "").strip())
        sync_in_use = 0
        sync_available = 0
        if self._sync_pool is not None:
            sync_in_use = len(getattr(self._sync_pool, "_in_use_connections", ()) or ())
            sync_available = len(getattr(self._sync_pool, "_available_connections", ()) or ())
        return {
            "configured": configured,
            "rate_limit_backend": settings.RATE_LIMIT_BACKEND,
            "fail_closed": bool(settings.RATE_LIMIT_FAIL_CLOSED or settings.is_production_environment),
            "max_connections": settings.REDIS_MAX_CONNECTIONS,
            "sync_pool_initialized": self._sync_pool is not None,
            "sync_in_use": sync_in_use,
            "sync_available": sync_available,
        }

    def check_health(self) -> dict[str, Any]:
        """Actively ping Redis when configured; return UNCONFIGURED/UNAVAILABLE truthfully."""
        settings = get_settings()
        if not (settings.REDIS_URL or "").strip():
            return {
                "integration_key": "REDIS",
                "status": "UNCONFIGURED",
                "latency_ms": None,
                "detail": "REDIS_URL is not configured; using local in-memory rate-limit/cache profile.",
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        client = self.get_sync_client()
        if client is None:
            return {
                "integration_key": "REDIS",
                "status": "UNAVAILABLE",
                "latency_ms": None,
                "detail": "Redis driver unavailable.",
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        started = time.perf_counter()
        try:
            ok = bool(client.ping())
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return {
                "integration_key": "REDIS",
                "status": "HEALTHY" if ok else "DEGRADED",
                "latency_ms": elapsed_ms,
                "detail": "Redis pooled connection responded to PING.",
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return {
                "integration_key": "REDIS",
                "status": "UNAVAILABLE",
                "latency_ms": elapsed_ms,
                "detail": f"Redis PING failed ({type(exc).__name__}).",
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

    # ------------------------------------------------------------------
    # Distributed Cache Helpers (safe fallback in dev/test)
    # ------------------------------------------------------------------

    def cache_get_json(self, key: str) -> Any | None:
        full_key = f"{self._prefix()}cache:{key}"
        client = self.get_sync_client()
        if client is not None:
            try:
                raw = client.get(full_key)
                return json.loads(raw) if raw is not None else None
            except Exception as exc:
                log.warning(f"Redis cache get fallback ({type(exc).__name__})")

        with self._lock:
            entry = self._memory_cache.get(full_key)
            if not entry:
                return None
            exp_ts, val = entry
            if time.time() > exp_ts:
                self._memory_cache.pop(full_key, None)
                return None
            return val

    def cache_set_json(self, key: str, value: Any, ttl_seconds: int = 120) -> None:
        full_key = f"{self._prefix()}cache:{key}"
        client = self.get_sync_client()
        if client is not None:
            try:
                client.setex(full_key, max(1, ttl_seconds), json.dumps(value, default=str))
                return
            except Exception as exc:
                log.warning(f"Redis cache set fallback ({type(exc).__name__})")

        with self._lock:
            self._memory_cache[full_key] = (time.time() + max(1, ttl_seconds), value)

    def cache_invalidate(self, key: str) -> None:
        full_key = f"{self._prefix()}cache:{key}"
        client = self.get_sync_client()
        if client is not None:
            try:
                client.delete(full_key)
            except Exception:
                pass
        with self._lock:
            self._memory_cache.pop(full_key, None)

    def cache_invalidate_prefix(self, prefix: str) -> int:
        full_prefix = f"{self._prefix()}cache:{prefix}"
        removed = 0
        client = self.get_sync_client()
        if client is not None:
            try:
                keys = list(client.scan_iter(match=f"{full_prefix}*", count=200))
                if keys:
                    removed += int(client.delete(*keys) or 0)
            except Exception as exc:
                log.warning(f"Redis cache prefix invalidation fallback ({type(exc).__name__})")
        with self._lock:
            doomed = [k for k in self._memory_cache if k.startswith(full_prefix)]
            for k in doomed:
                self._memory_cache.pop(k, None)
            removed = max(removed, len(doomed))
        return removed


redis_manager = RedisManager()
