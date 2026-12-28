# Runbook 06 – Security Incident Response

**Scope:** Suspected credential compromise, abnormal auth/rate-limit spikes, IDOR attempt, or encryption key exposure.

## 1. Immediate Containment (First 15 Minutes)
1. Inspect correlation `request_id` and structured JSON logs in central sink (remember `redact_sensitive_data` masks tokens/passwords/PHI with `***REDACTED***`).
2. Check `/api/v1/metrics` (`SYSTEM_ADMIN` token required) for spikes in `auth_failures`, `authz_denials`, and `rate_limit_events`.
3. Query `audit_logs` (read-only) for suspicious actor IPs, role escalation attempts, cross-hospital queries, or unexpected consent grants.
4. Revoke compromised user sessions (deactivate user / rotate refresh tokens / block attacker CIDR at reverse proxy WAF).

## 2. Secret / Key Compromise Containment
- **`JWT_SECRET` or `JWT_REFRESH_SECRET` compromised:** Rotate secret in KMS, restart backend pods (invalidating active tokens immediately), require users to re-authenticate.
- **`AUTH_SESSION_SECRET` compromised:** Rotate identically across `frontend` and `api_v2`, invalidating all Next.js BFF HttpOnly session cookies immediately.
- **`MEDICAL_DOCUMENT_ENCRYPTION_KEY` compromised:** Generate new key in KMS, execute controlled dual-key re-encryption job (`MNX1` envelope), verify 100% checksum/decryption, then retire compromised key.
- **Database/Redis credentials compromised:** Create new least-privilege role credential in KMS, roll pods, revoke compromised DB/Redis role.

## 3. Evidence Preservation & Post-Incident Actions
- Snapshot `audit_logs`, reverse-proxy access logs, and container digests before terminating affected nodes.
- Comply with clinical breach notification timelines if verified unauthorized PHI access occurred.
