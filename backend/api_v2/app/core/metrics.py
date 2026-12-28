"""MediNexus AI API v2 - Truthful In-Process Metrics Abstraction.

Provides a thread-safe, provider-neutral metrics registry for operational visibility.
Clearly demarcates in-process tracking from deferred external collectors (Prometheus/OTel).
"""

from collections import defaultdict
from datetime import datetime, timezone
import threading
import time
from typing import Any


class MetricsCollector:
    """Thread-safe, in-process metrics collector with zero fabricated external dependencies."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._start_time = time.time()
        self._init_metrics()

    def _init_metrics(self) -> None:
        self._total_requests: int = 0
        self._status_code_counts: dict[int, int] = defaultdict(int)
        self._method_counts: dict[str, int] = defaultdict(int)
        self._route_counts: dict[str, int] = defaultdict(int)

        # Latency statistics (ms)
        self._latency_count: int = 0
        self._latency_sum_ms: float = 0.0
        self._latency_min_ms: float = float("inf")
        self._latency_max_ms: float = 0.0

        # Security & Reliability event counters
        self._auth_failures: int = 0
        self._authz_denials: int = 0
        self._rate_limit_events: int = 0
        self._database_errors: int = 0
        self._domain_errors: int = 0
        self._slow_requests: int = 0

    def record_request(
        self,
        method: str,
        path: str,
        status_code: int,
        duration_ms: float,
    ) -> None:
        """Record an observed HTTP request completion with latency and status."""
        with self._lock:
            self._total_requests += 1
            self._status_code_counts[status_code] += 1
            self._method_counts[method.upper()] += 1

            # Bounded route tracking to avoid memory explosion with high cardinality paths
            if len(self._route_counts) < 500:
                self._route_counts[path] += 1

            # Latency summary
            self._latency_count += 1
            self._latency_sum_ms += duration_ms
            if duration_ms < self._latency_min_ms:
                self._latency_min_ms = duration_ms
            if duration_ms > self._latency_max_ms:
                self._latency_max_ms = duration_ms

            # Category increments
            if status_code == 401:
                self._auth_failures += 1
            elif status_code == 403:
                self._authz_denials += 1
            elif status_code == 429:
                self._rate_limit_events += 1
            elif status_code >= 500:
                self._domain_errors += 1

    def record_auth_failure(self) -> None:
        """Increment authentication failure counter."""
        with self._lock:
            self._auth_failures += 1

    def record_authz_denial(self) -> None:
        """Increment authorization denial counter."""
        with self._lock:
            self._authz_denials += 1

    def record_rate_limit_event(self) -> None:
        """Increment rate-limit enforcement counter."""
        with self._lock:
            self._rate_limit_events += 1

    def record_database_error(self) -> None:
        """Increment database operational failure counter."""
        with self._lock:
            self._database_errors += 1

    def record_domain_error(self) -> None:
        """Increment application domain error counter."""
        with self._lock:
            self._domain_errors += 1

    def record_slow_request(self) -> None:
        """Increment detected slow requests counter."""
        with self._lock:
            self._slow_requests += 1

    def reset_for_testing(self) -> None:
        """Reset internal counters for clean, deterministic test assertions."""
        with self._lock:
            self._init_metrics()
            self._start_time = time.time()

    def get_snapshot(self) -> dict[str, Any]:
        """Return an immutable snapshot of all collected in-process metrics."""
        with self._lock:
            uptime = round(time.time() - self._start_time, 2)
            avg_latency = (
                round(self._latency_sum_ms / self._latency_count, 2)
                if self._latency_count > 0
                else 0.0
            )
            min_latency = (
                round(self._latency_min_ms, 2)
                if self._latency_min_ms != float("inf")
                else 0.0
            )

            return {
                "provider": "in_process",
                "external_integration": "DEFERRED",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "uptime_seconds": uptime,
                "requests_total": self._total_requests,
                "status_code_distribution": {str(k): v for k, v in sorted(self._status_code_counts.items())},
                "http_methods": dict(self._method_counts),
                "latency_summary_ms": {
                    "count": self._latency_count,
                    "avg_ms": avg_latency,
                    "min_ms": min_latency,
                    "max_ms": round(self._latency_max_ms, 2),
                },
                "security_metrics": {
                    "auth_failures_total": self._auth_failures,
                    "authz_denials_total": self._authz_denials,
                    "rate_limit_events_total": self._rate_limit_events,
                },
                "reliability_metrics": {
                    "database_errors_total": self._database_errors,
                    "domain_errors_total": self._domain_errors,
                    "slow_requests_total": self._slow_requests,
                },
            }


# Global metrics registry singleton
metrics = MetricsCollector()
