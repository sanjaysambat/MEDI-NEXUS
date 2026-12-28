# Runbook 04 – Redis 7 Sentinel Failover & Recovery

**Scope:** Handling Redis primary outage, Sentinel quorum promotion, or fail-closed `HTTP 503` alerts on auth routes.

## 1. Expected Behavior Under Outage
- Under `ENVIRONMENT=production` (`RATE_LIMIT_FAIL_CLOSED=True`), `SlidingWindowRateLimiter` rejects `/api/v1/auth/register`, `/api/v1/auth/login`, and `/api/v1/auth/refresh` with **HTTP 503** instead of falling back to per-worker memory.
- `MediNexusRedisSentinelQuorumLost` alert triggers if master `medinexus-ratelimit` becomes unreachable.

## 2. Triage & Verification
1. Inspect Sentinel quorum status on Sentinel nodes (TLS port `26379`):
   ```bash
   redis-cli --tls --cert /etc/redis/tls/client.crt --key /etc/redis/tls/client.key --cacert /etc/redis/tls/ca.crt -p 26379 SENTINEL master medinexus-ratelimit
   redis-cli --tls ... -p 26379 SENTINEL replicas medinexus-ratelimit
   ```
2. Verify whether Sentinel elected a new healthy primary (`quorum = 2`, `down-after-milliseconds = 5000`).
3. Confirm application `REDIS_URL` resolves to the promoted primary / Sentinel service endpoint without TLS handshake failure.

## 3. Manual Failover (If Primary Hung But Quorum Delayed)
```bash
redis-cli --tls --cert ... -p 26379 SENTINEL failover medinexus-ratelimit
```
Monitor replica promotion and verify `/api/v1/auth/login` rate-limit buckets recover across all backend workers (no `HTTP 503`).

## 4. Failed Node Replacement
- Rejoin replacement replica using `deploy/redis/redis-prod.conf` (`protected-mode yes`, `port 0`, `tls-port 6380`, `FLUSHALL`/`FLUSHDB`/`CONFIG`/`DEBUG` disabled) and confirm full replication sync (`master_link_status:up`).
