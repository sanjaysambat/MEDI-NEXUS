# MediNexus AI API v2 — Staging & Production Deployment Design & Architecture Specification

**Document Version:** 1.0.0  
**Phase:** Step 22 — Task 1 (Infrastructure Inventory & Target Staging Design Only)  
**Status:** DESIGN & INVENTORY SPECIFICATION ONLY (Read-Only / Zero Cloud Resources Created)  
**Service:** `medinexus-api-v2`  
**Base Image:** `python:3.12-slim`  
**Container User:** `appuser` (UID: 1001, GID: 1001)  

---

## 1. Architectural Guardrails & Safety Declarations

> [!IMPORTANT]
> **Zero Cloud Deployment Mandate:**
> This document specifies the design, contract, and staging deployment architecture for MediNexus AI API v2.
> **No cloud resources (AWS, GCP, Azure, Render, Supabase, Vercel) are created, and no live deployment is executed during this step.**

> [!IMPORTANT]
> **Database Immutability Policy:**
> **API v2 container runtime DOES NOT modify the PostgreSQL schema and NEVER executes Alembic migrations automatically on startup.**
> The PostgreSQL database schema and clinical records remain strictly preserved. Staging and production database migrations require independent, planned operational maintenance windows and explicit manual sign-off.

> [!NOTE]
> **Legacy Backend Isolation:**
> The legacy backend under `backend/app` remains 100% untouched and unreferenced. API v2 operates as an independent, modular service under `backend/api_v2`.

---

## 2. Target Staging Deployment Architecture

```mermaid
flowchart TD
    subgraph VCS["Version Control & Automation"]
        GH["GitHub Repository<br/>(main / release tags)"]
        GHA["GitHub Actions CI/CD<br/>(api-v2-ci.yml & api-v2-release.yml)"]
        CR["Container Registry<br/>(GHCR / Docker Hub / AWS ECR)"]
        GH -->|Push / Tag / Dispatch| GHA
        GHA -->|Build, Test & Tag: medinexus-api-v2:SHA| CR
    end

    subgraph StagingEnv["Staging Environment (Target)"]
        Ingress["Staging TLS Ingress / Reverse Proxy<br/>(Port 443 -> Port 8000)"]
        StagingContainer["Staging API Container (Port 8000)<br/>• Non-Root (appuser:1001)<br/>• FastAPI + Uvicorn<br/>• Read-only Filesystem Compatible"]
        Ingress -->|Forward HTTP /api/*| StagingContainer
    end

    subgraph StorageLayer["Data & Persistence Layer"]
        PostgresDB[("PostgreSQL 15+ Cluster<br/>(Managed Supabase / RDS Staging)<br/>• SSL Required<br/>• Async Connection Pool")]
        StagingContainer -->|TCP + SSL (asyncpg)| PostgresDB
    end

    subgraph FutureClients["Client & External Integrations (Future)"]
        FE["Next.js 15 Frontend<br/>(Vercel / Staging Host)"]
        ExtSvc["External Healthcare Services<br/>• ABDM Gateway<br/>• SMS / Email Notification<br/>• Telemedicine TURN"]
        FE -.->|HTTPS /api/v1| Ingress
        StagingContainer -.->|Outbound HTTPS| ExtSvc
    end

    CR -->|Pull Immutable SHA Tag| StagingContainer
```

---

## 3. Inventory: Currently Implemented vs. Future / Not Yet Configured

| Component / Subsystem | Status | Current Codebase Reality | Future / Staging Work Required |
|:---|:---:|:---|:---|
| **FastAPI Backend (API v2)** | **CURRENTLY IMPLEMENTED** | 17 domain API routers mounted under `/api/v1` in `backend/api_v2/app/`. 728/728 unit/regression tests passing. | Configure staging domain DNS and TLS termination. |
| **Container Architecture** | **CURRENTLY IMPLEMENTED** | Multi-stage Dockerfile (`python:3.12-slim`), non-root `appuser` (1001:1001), healthcheck configured, `docker-entrypoint.sh` signal forwarding. | Build on native Linux runner in CI and publish to registry. |
| **Production Dependencies** | **CURRENTLY IMPLEMENTED** | [requirements-prod.txt](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/requirements-prod.txt) with locked packages. Zero test dependencies. | None. Production requirements are frozen. |
| **CI Automation Pipeline** | **CURRENTLY IMPLEMENTED** | [.github/workflows/api-v2-ci.yml](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/.github/workflows/api-v2-ci.yml) (5 stages: Static Safety, Pytest, Security & SBOM, Docker Build, Container Smoke Test). | Activate upon repository push to remote. |
| **Release Automation** | **CURRENTLY IMPLEMENTED** | [.github/workflows/api-v2-release.yml](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/.github/workflows/api-v2-release.yml) with dry-run default, registry publication guards, release manifest packaging. | Configure repository secrets (`REGISTRY_URL`, `CONTAINER_REGISTRY_TOKEN`). |
| **Supply Chain SBOM** | **CURRENTLY IMPLEMENTED** | CycloneDX 1.5 JSON SBOM ([sbom-api-v2.json](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/sbom-api-v2.json)) and generator script. | Attach SBOM artifact automatically to GitHub releases. |
| **Liveness & Readiness Probes** | **CURRENTLY IMPLEMENTED** | `GET /health/live` (process alive) and `GET /health/ready` (verifies DB connectivity) in `app/main.py`. | Wire container orchestrator probes (liveness, readiness). |
| **Container Registry** | **FUTURE / NOT CONFIGURED** | Image build tested in CI dry-run. No remote registry configured or connected. | Provision GitHub Packages (GHCR), Docker Hub, or AWS ECR repository. |
| **Staging Cloud Compute** | **FUTURE / NOT CONFIGURED** | Zero cloud compute resources created. Local Windows environment verified. | Provision staging container host (Render Web Service / AWS ECS / Cloud Run). |
| **Staging Database** | **FUTURE / NOT CONFIGURED** | Local SQLite isolated test database. PostgreSQL production models ready. | Provision cloud staging PostgreSQL instance (e.g., Supabase / RDS) with SSL. |
| **Frontend Integration** | **FUTURE / NOT CONFIGURED** | Next.js 15 frontend currently targets legacy endpoints. | Update `NEXT_PUBLIC_API_URL` to staging API v2 URL and align schemas. |
| **External Integrations** | **FUTURE / NOT CONFIGURED** | ABDM FHIR mappers and Telemedicine provider stubs exist in API v2. | Inject live provider API keys for SMS, Turn server (Metered.ca), ABDM sandbox. |

---

## 4. Exact Staging Deployment Contract

Any staging target (Render Web Service, AWS ECS Fargate, GCP Cloud Run, Kubernetes) must fulfill this formal contract:

### A. Networking & Ingress
* **Internal Listener Port:** `8000` (`HOST=0.0.0.0`).
* **Protocol:** HTTP/1.1 or HTTP/2 behind a TLS-terminating reverse proxy / load balancer.
* **Header Forwarding:** Ingress must forward `X-Forwarded-For`, `X-Forwarded-Proto`, and `X-Request-ID`. Uvicorn is invoked with `--proxy-headers --forwarded-allow-ips *`.
* **CORS Policy:** Strict whitelist. Wildcard `*` is strictly disallowed when `allow_credentials=True`.

### B. Health & Observability Probes
* **Process Liveness Probe:**
  * **Path:** `GET /health/live`
  * **Expected Response:** HTTP 200 `{"status": "healthy", "service": "medinexus-api-v2", "timestamp": "..."}`
  * **Orchestrator Settings:** Initial delay: 10s, Period: 15s, Timeout: 3s, Failure threshold: 3.
  * **Behavior:** Verifies the event loop and ASGI server are responsive without touching external databases.
* **Database Readiness Probe:**
  * **Path:** `GET /health/ready`
  * **Expected Response:**
    * Healthy: HTTP 200 `{"status": "healthy", "database": "connected", "service": "medinexus-api-v2", ...}`
    * Unhealthy: HTTP 503 `{"status": "unavailable", "database": "unreachable", ...}`
  * **Orchestrator Settings:** Initial delay: 15s, Period: 10s, Timeout: 5s, Failure threshold: 2.
  * **Behavior:** Executes `SELECT 1` ping via `asyncpg`. Container does not receive public ingress traffic until readiness passes.
* **General Health:** `GET /health` returns HTTP 200 `{"status": "healthy"}`.
* **Root Status:** `GET /` returns HTTP 200 `{"message": "MediNexus AI API", "version": "2.0.0", "status": "running"}`.

### C. Container Lifecycle & Process Governance
* **User Privileges:** Unprivileged system user `appuser` (UID: `1001`, GID: `1001`). No `root` execution or `sudo`.
* **Signal Handling:** Docker entrypoint script forwards `SIGTERM` directly to Uvicorn process (PID 1). Graceful drain period: 15–30 seconds.
* **Statelessness:** Zero local disk state. Ephemeral container file system. Fully compatible with read-only root filesystems.

---

## 5. Staging Compute Provider Evaluation & Selection

### A. Provider Evaluation Matrix (12 Criteria)

| Evaluation Criterion | Render (Recommended) | AWS ECS / Fargate | Google Cloud Run | Azure Container Apps | Kubernetes (EKS/GKE) |
|---|---|---|---|---|---|
| **1. Docker Image Support** | Native Linux multi-stage Docker support | Native container task definitions | Native OCI container runtime | Native container app revision | Native Pod specification |
| **2. GHCR Compatibility** | Direct pull from `ghcr.io` with credentials | Requires IAM, Secrets Manager & KMS integration | Pulls via Workload Identity / secret | Pulls via registry secret credentials | Pulls via `imagePullSecrets` |
| **3. Automated HTTPS/TLS** | Automatic free managed Let's Encrypt TLS | Requires ACM, ALB & Route53 | Automatic managed Google TLS | Automatic managed TLS | Requires cert-manager & Ingress |
| **4. Health / Readiness Probes** | Configurable `healthCheckPath` (`/health/live`) | Container definition healthcheck | Startup & liveness HTTP probes | HTTP liveness & readiness probes | `livenessProbe` & `readinessProbe` |
| **5. Env & Secret Injection** | Dashboard UI + `render.yaml` envVars | AWS Secrets Manager / Parameter Store | GCP Secret Manager env injection | Azure Key Vault secret reference | Kubernetes Secret / ConfigMap |
| **6. Networking (Public/Private)**| Public TLS ingress with DDoS protection | VPC, Subnets, NAT Gateway, Route Tables | Serverless VPC access connector | Virtual Network integration | CNI, Service mesh, Ingress |
| **7. PostgreSQL Connectivity** | Outbound TCP over TLS (`?ssl=require`) | Direct or via VPC peering / RDS | Direct or via Cloud SQL Auth Proxy | Direct or via Azure Database VNet | Direct or via external service/proxy |
| **8. Predictable Rollback** | 1-click redeploy to previous immutable tag | Update Task Definition revision | Revert traffic percentage to prior revision| Revert to previous active revision | `kubectl rollout undo` |
| **9. Deployment Simplicity** | **Very High** (student/team friendly) | **Low** (requires extensive AWS plumbing) | **Moderate** (IAM/billing setup) | **Moderate** (Resource group setup) | **Very Low** (steep learning curve) |
| **10. Operational Overhead** | **Minimal** (fully managed PaaS) | **High** (VPC, IAM, NAT maintenance) | **Low-Moderate** (GCP project setup) | **Moderate** (Azure subscription setup) | **Extreme** (cluster maintenance) |
| **11. Cost / Free-Tier Fit** | **$0.00 / Free tier** available | High (NAT Gateway alone costs ~$32/mo) | Free tier available (requires credit card)| Free grant available (requires credit card)| High (control plane $70+/mo + nodes) |
| **12. Fit with API v2 Docker** | **Exact match** (matches Phase 5m blueprint)| Good fit, but excessive infrastructure | Good fit, but complex cloud IAM | Good fit, but higher complexity | Overkill for staging |

### B. Selected Provider: Render (Web Service)

**Selection Rationale:**
1. **Existing Architectural Alignment:** Render was pre-evaluated, blueprinted, and approved in the project's Phase 5m planning artifacts (`phase_5m1_render_configuration.md`, `phase_5m_staging_architecture.md`).
2. **Cost & Sustainability for Student/Team Project:** Render provides an authentic zero-cost ($0.00) free-tier Web Service without requiring complex credit card authorizations, AWS NAT Gateway charges, or Kubernetes control plane fees.
3. **Container & Port Compatibility:** Directly supports our `HOST=0.0.0.0` and `PORT=8000` configuration.
4. **Health Probe Alignment:** Render's `healthCheckPath` natively polls `GET /health/live`, ensuring zero traffic is routed until the ASGI event loop is active.
5. **Decoupled Application Rollback:** Render allows 1-click switching of image tags to any previous immutable commit SHA tag (`ghcr.io/<owner>/medinexus-api-v2:sha-<PREV_SHA>`) with zero database corruption risk.

### C. Render Web Service Staging Configuration

* **Service Type:** Web Service (Docker)
* **Image Repository:** `ghcr.io/<github-owner>/medinexus-api-v2:sha-<GIT_COMMIT_SHA>`
* **Internal Listener Port:** `8000`
* **Health Check Path:** `/health/live`
* **Startup Command / Entrypoint:** Pre-packaged `docker-entrypoint.sh` executing `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 ...` (replaces PID 1 for graceful `SIGTERM`).
* **Database Immutability Policy:** The container entrypoint and Uvicorn runtime **NEVER execute Alembic migrations on startup**.
* **PostgreSQL Connectivity:** Connects outbound via TCP over TLS to the staging database (e.g. Supabase staging) with `?ssl=require`.

### D. Alternative Provider Equivalent Models (For Future Cloud Migrations)

* **Google Cloud Run:** Serverless container revision model; ingress mapped to port 8000; liveness probe configured to `/health/live`; secrets mounted via GCP Secret Manager; traffic split allows instant rollback.
* **AWS ECS / Fargate:** Serverless container task running within private subnet; ALB listener routing port 443 to target group port 8000; container definition polling `/health/live`; task definition revision updates handle rollbacks.
* **Azure Container Apps:** Microservice container app managed via Envoy ingress; HTTP probes on port 8000; revisions track immutable SHA tags with 1-click active revision switching.

---

## 6. Environment Variables & Secret Catalog (Names Only)

> [!CAUTION]
> **Zero Plaintext Secrets Policy:**
> Real credentials and secret values must NEVER be committed to Git or hardcoded into Dockerfile layers.
> All secrets must be injected at runtime via orchestration mechanisms.

### Required Environment Variables (Non-Sensitive Configuration)

| Variable Name | Staging Default / Value | Description |
|:---|:---|:---|
| `ENVIRONMENT` | `staging` | Runtime environment identifier (disables debug stacks). |
| `PROJECT_NAME` | `MediNexus AI API (Staging)` | Service branding. |
| `VERSION` | `2.0.0` | Application release version. |
| `API_V1_STR` | `/api/v1` | Base API router prefix. |
| `DEBUG` | `False` | Disables debug tracebacks and OpenAPI interactive mutate tools. |
| `HOST` | `0.0.0.0` | Network binding interface. |
| `PORT` | `8000` | HTTP listening port. |
| `CORS_ORIGINS` | `["https://staging.medinexus.health"]` | Whitelisted frontend origins (JSON array or comma-separated). |
| `DB_ECHO` | `False` | Disables verbose SQL logging to prevent PHI exposure. |
| `ACCESS_TOKEN_MINUTES` | `15` | JWT access token lifespan. |
| `REFRESH_TOKEN_DAYS` | `7` | JWT refresh token lifespan. |
| `MAX_FAILED_LOGINS` | `5` | Failed attempts before temporary account lockout. |
| `LOCKOUT_MINUTES` | `15` | Account lockout duration. |
| `ALGORITHM` | `HS256` | JWT signature algorithm. |
| `SLOW_REQUEST_THRESHOLD_MS` | `1000.0` | Threshold to log slow requests. |
| `ENABLE_SECURITY_HEADERS` | `True` | Injects `nosniff`, `DENY`, and CORS headers. |
| `MAX_REQUEST_BODY_BYTES` | `10485760` | Maximum request payload size (10 MB). |
| `MAX_HEADER_BYTES` | `8192` | Maximum HTTP header size (8 KB). |

### Required Secrets (Names ONLY — Sensitive)

| Secret Name | Purpose | Target Secret Store Location |
|:---|:---|:---|
| `DATABASE_URL` | PostgreSQL connection string (`postgresql+asyncpg://...`) with `?ssl=require`. | Cloud Secret Manager / Staging Environment Secret |
| `POSTGRES_PASSWORD` | Fallback DB password if using discrete host/port parameters. | Cloud Secret Manager |
| `JWT_SECRET` | Cryptographic secret for signing and validating Access JWTs (min 32 chars). | Cloud Secret Manager |
| `JWT_REFRESH_SECRET`| Cryptographic secret for signing and rotating Refresh JWTs (min 32 chars). | Cloud Secret Manager |
| `SECRET_KEY` | Optional master application secret fallback. | Cloud Secret Manager |
| `CONTAINER_REGISTRY_TOKEN` | Token / PAT used by CI to push container images to registry. | GitHub Actions Secrets |
| `REGISTRY_USERNAME` | Registry user/robot account for image publication. | GitHub Actions Secrets / Environment |
| `REGISTRY_URL` | Target container registry endpoint (e.g. `ghcr.io` or Docker Hub). | GitHub Actions Variables |

---

## 7. Target Container Registry Specification: GitHub Container Registry (GHCR)

MediNexus AI standardizes on **GitHub Container Registry (GHCR)** as the target registry for staging and production container images:

### A. Registry Identity & Image Naming Convention
* **Registry Host:** `ghcr.io`
* **Expected Fully Qualified Image:** `ghcr.io/<github-owner>/medinexus-api-v2`  
  *(Note: OCI specifications mandate that repository and image names must be entirely lowercase)*
* **Immutable Deployment Tag:** `sha-<GIT_COMMIT_SHA>` (e.g. `ghcr.io/<github-owner>/medinexus-api-v2:sha-1a2b3c4d...`)
* **Optional Semantic Release Tag:** `v<MAJOR>.<MINOR>.<PATCH>` (e.g. `ghcr.io/<github-owner>/medinexus-api-v2:v2.0.0-rc1`)
* **Mutable Tag Policy:** The `latest` tag is **STRICTLY PROHIBITED** from serving as a deployment reference in orchestrators. Staging and production manifests must lock to immutable `sha-<GIT_COMMIT_SHA>` tags only.

### B. GitHub Actions Authentication & Token Mechanism (Least Privilege)
* **Authentication Method:** GitHub's native `GITHUB_TOKEN` provided automatically to the workflow runner.
* **Runner Action:** `docker/login-action@v3` targeting `ghcr.io` with username `${{ github.actor }}` and password `${{ secrets.GITHUB_TOKEN }}`.
* **Least Privilege Workflow Permissions:**
  ```yaml
  permissions:
    contents: read    # Clone repository and read commit history
    packages: write   # Push images to GHCR
  ```
  No additional broad or elevated permissions (such as `admin` or `write-all`) are permitted.
* **Optional Secret (Fallback for External Repositories):**
  * `CONTAINER_REGISTRY_TOKEN`: Personal Access Token (PAT) with `write:packages` scope (used only if publishing cross-organization or outside GitHub Actions context).

### C. Release Publishing Guard & Dry-Run Enforcement
* **Dry-Run Default:** The release workflow operates in dry-run mode (`dry_run: true`) by default.
* **Execution Condition:** Registry push is strictly conditional on explicit user dispatch with `dry_run: false` and verified repository access:
  ```yaml
  if: ${{ env.REGISTRY_URL != '' && env.REGISTRY_USERNAME != '' && inputs.dry_run == false }}
  ```
* **Zero Real Secrets Committed:** No credentials, tokens, or passwords exist in repository source code or Dockerfile layers.

---

## 8. Safe Staging Deployment Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / Release Lead
    participant GHA as GitHub Actions
    participant Reg as Container Registry
    participant Staging as Staging Orchestrator
    participant DB as Staging PostgreSQL

    Dev->>GHA: Push Release Tag (v2.0.0-rc1) or Dispatch
    rect rgb(240, 248, 255)
        Note over GHA: Stage 1: Build & Static Validation
        GHA->>GHA: Compile Python AST (compileall)
        GHA->>GHA: Secret & .env Scan
        Note over GHA: Stage 2: Automated Testing
        GHA->>GHA: Run Pytest Suite (728 tests mandatory 100% pass)
        Note over GHA: Stage 3: Security & SBOM
        GHA->>GHA: Generate CycloneDX 1.5 JSON SBOM
        GHA->>GHA: Verify non-root user (appuser:1001)
        Note over GHA: Stage 4: Docker Build & Smoke Test
        GHA->>GHA: Build Linux container with Buildx
        GHA->>GHA: Smoke test /health/live, /, /openapi.json
    end

    rect rgb(255, 250, 240)
        Note over GHA,Reg: Stage 5: Image Publication
        GHA->>Reg: Push image: medinexus-api-v2:sha-<GIT_SHA>
        GHA->>Reg: Push tag: medinexus-api-v2:2.0.0-rc1
    end

    rect rgb(245, 255, 245)
        Note over Staging,DB: Stage 6: Staging Deployment
        Staging->>Reg: Pull medinexus-api-v2:sha-<GIT_SHA>
        Staging->>Staging: Inject runtime secrets (JWT, DATABASE_URL)
        Staging->>Staging: Launch container (PID 1 uvicorn)
        Staging->>Staging: Probe GET /health/live (Process OK)
        Staging->>DB: Probe GET /health/ready (SELECT 1 via asyncpg)
        DB-->>Staging: DB Connected (HTTP 200)
        Staging->>Staging: Route active staging traffic
    end

    rect rgb(255, 240, 245)
        Note over Staging: Automated Verification & Rollback Gate
        alt Liveness or Readiness Fails (HTTP 503 / Timeout)
            Staging->>Reg: Pull previous healthy tag (medinexus-api-v2:sha-<PREV_SHA>)
            Staging->>Staging: Revert traffic to previous container
            Note over Staging: Rollback complete. Zero DB corruption.
        else All Checks Pass (HTTP 200)
            Note over Staging: Staging Deployment GO. Ready for E2E tests.
        end
    end
```

### Deployment Step Checklist
1. **Pre-Deployment Static Validation:** Verify code syntax, ensure zero committed secrets.
2. **Regression Testing Gate:** All 728 Pytests must pass in SQLite isolation before building images.
3. **Container Build & Local Smoke Test:** Build container image; verify `/health/live`, `/health`, `/`, and `/openapi.json`.
4. **Deterministic Image Publication:** Tag with immutable Git commit SHA and semantic version tag; publish to registry.
5. **Staging Orchestrator Update:** Deploy image referencing immutable Git SHA. Inject secrets into runtime environment.
6. **Liveness & Readiness Verification:** Orchestrator probes `/health/live` and `/health/ready`.
7. **Post-Deployment Smoke Test:** Run automated curl / HTTP checks against staging domain.
8. **Decoupled Rollback:** Revert instantly to previous known-good immutable Git SHA tag if any probe fails.

---

## 9. Rollback Strategy via Immutable Git SHA Tags

* **Tag Immutability:** Every CI release builds an image tagged with the exact Git commit SHA (`medinexus-api-v2:sha-<GIT_SHA>`). Git commit SHAs are mathematically collision-resistant and immutable.
* **Zero Database Coupling:** Because the container runtime **never runs database migrations**, rolling back an application image tag has zero database schema side-effects.
* **Instant Traffic Reversion:** If staging verification fails:
  1. The staging deployment manifest image reference is updated back to `medinexus-api-v2:sha-<PREVIOUS_KNOWN_GOOD_SHA>`.
  2. The orchestrator pulls the cached image and restarts the container.
  3. Traffic is restored within seconds with zero data loss or schema conflicts.

---

## 10. Database Safety & Immutability Policy

To protect patient records and database consistency:
1. **No Startup Migrations:** The container startup command (`uvicorn app.main:app ...`) and entrypoint script (`docker-entrypoint.sh`) NEVER execute `alembic upgrade head`.
2. **Zero Schema Alterations:** API v2 operates against the existing 11 Alembic migrations without modifying, adding, or deleting schema definitions.
3. **No Destructive Operations:** Prohibit `DROP TABLE`, `ALTER TABLE DROP COLUMN`, and `TRUNCATE` across all application services.
4. **Maintenance Window Protocol:** Any future database schema additions must be executed:
   - Out-of-band during scheduled maintenance windows.
   - Using backwards-compatible additive migrations only.
   - Requiring explicit operator approval and dry-run verification prior to execution.

---

## 11. Staging Database Strategy & Provider Specification (Supabase PostgreSQL)

### A. Three-Tier Database Isolation Model
To ensure absolute data isolation and eliminate the risk of accidental development or production data corruption, the MediNexus platform operates across three strictly separated database environments:

| Environment | Database Target | Purpose / Scope | Access Rules |
|---|---|---|---|
| **Development** | `localhost:5432/medinexus` (or local SQLite `./test.db` for tests) | Local feature iteration, unit tests, and isolated fixtures. | Strictly local. Never exposed to public internet or staging containers. |
| **Staging** | Managed Supabase PostgreSQL (e.g., `db.<staging-ref>.supabase.co`) | Pre-production validation, E2E testing with synthetic personas (`alice.e2e@medinexus.health`), and regression audits. | Accessible only via SSL (`?ssl=require`) from Render staging container and authorized developer IPs. |
| **Production** | Separately controlled, highly available cloud PostgreSQL cluster | Live clinical data, PHI, and real patient records. | Complete physical/logical isolation. Staging credentials and containers have zero access. |

### B. Staging PostgreSQL Provider Evaluation Matrix

| Evaluation Dimension | Supabase PostgreSQL (Recommended) | Render PostgreSQL | Neon PostgreSQL | AWS RDS PostgreSQL |
|---|---|---|---|---|
| **1. PostgreSQL Compatibility** | Full PostgreSQL 15/16 engine | Standard PostgreSQL 15/16 | Serverless PostgreSQL 15/16 | Enterprise PostgreSQL 15/16 |
| **2. asyncpg Compatibility** | 100% compatible via direct pooler | 100% compatible | Compatible via connection string | 100% compatible |
| **3. SQLAlchemy Compatibility** | Native async driver support | Native async driver support | Native async driver support | Native async driver support |
| **4. Mandatory TLS/SSL** | Enforced default (`?ssl=require`) | Enforced default | Enforced default | Requires manual parameter group |
| **5. Connection Pooling** | Built-in Supavisor (Port 6543 / 5432) | Basic connection limit | Serverless proxy pooler | Requires AWS RDS Proxy ($$) |
| **6. Automated Backups** | Daily automated backups | Automated backups | Point-in-time branch backups | Automated snapshots |
| **7. Cost / Free-Tier Fit** | **Permanent Free Tier** (500 MB DB) | **30-Day Expiry** on free tier | Generous free tier | Free tier expires in 12 months |
| **8. Render Compatibility** | High (direct outbound over TLS) | High (internal Render network) | High (direct outbound over TLS) | Requires VPC peering / public IP |
| **9. Operational Simplicity** | Very high (browser UI, SQL editor) | High | High | Low (complex IAM and VPC) |
| **10. Existing Repo Evidence** | **Pre-planned in Phase 5m artifacts** | Considered, but 30d expiry issue | No prior blueprint | No prior blueprint |

**Recommended Provider:** **Supabase PostgreSQL**  
*Rationale:* Supabase provides a perpetual zero-cost free tier ($0.00) without the 30-day deletion policy of Render free databases, requires zero AWS VPC configuration, enforces mandatory SSL encryption, and perfectly matches the existing Phase 5m architecture design (`phase_5m1_supabase_configuration.md`).

### C. API v2 Connection String Architecture & Normalization
* **Required Driver:** `postgresql+asyncpg://` (mandatory for SQLAlchemy 2.0 async engine).
* **Automatic URI Normalization:** API v2's configuration engine ([app/core/config.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/core/config.py)) automatically detects standard cloud URLs beginning with `postgresql://` or `postgres://` and normalizes them to `postgresql+asyncpg://`.
* **Mandatory SSL Parameter:** Remote staging databases require TLS in transit. The parameter `?ssl=require` must be appended:
  ```text
  postgresql://<STAGING_USER>:<STAGING_PASSWORD>@db.<STAGING_PROJECT_REF>.supabase.co:5432/postgres?ssl=require
  ```
* **Connection Pooling Parameters:**
  * Engine initialized with `pool_pre_ping=True` in [app/db/session.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/db/session.py) to transparently recycle dropped connections without crashing API workers.
  * AsyncSession configured with `expire_on_commit=False`, `autocommit=False`, `autoflush=False`.

### D. Application Database Safety Verification
A comprehensive audit of API v2 runtime and deployment assets confirms:
1. **Startup Migrations:** ZERO startup migration commands exist in `app/main.py`, `app/db/session.py`, or `Dockerfile`.
2. **Container Entrypoint:** [docker-entrypoint.sh](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/docker-entrypoint.sh) performs environment pre-flight validation and replaces shell PID with Uvicorn via `exec "$@"`. It **never runs `alembic upgrade`**.
3. **Table Creation on Startup:** ZERO `Base.metadata.create_all()` calls exist in application code.
4. **Destructive Queries:** Zero destructive DDL queries (`DROP TABLE`, `TRUNCATE`, `ALTER TABLE DROP COLUMN`) exist in application routes or services.
5. **Readiness Probe Safety:** The `/health/ready` probe executes exclusively `SELECT 1` via `app.core.safety.check_database_health()` without inspecting, locking, or mutating any table.

### E. Alembic Migration Inventory & Execution Protocol
* **Migration Directory:** `backend/alembic/versions/`
* **Linear Migration Sequence:** Exactly **11 migrations** form a continuous chain from `0001_initial_schema.py` to `0011_reference_catalogs_and_provenance.py`.
* **Zero New Migrations:** API v2 introduces zero schema changes and zero new migration files.
* **Out-of-Band Execution Protocol:** Migrations are strictly decoupled from container deployment. When initializing a new staging database, schema initialization is performed as an explicit, out-of-band manual maintenance task:
  ```bash
  alembic upgrade head
  ```
  Containers are deployed ONLY after schema verification is complete.

### F. Future Staging Database Provisioning Sequence (Design Only — Not Executed)
```
1. Create isolated Supabase project ("medinexus-staging")
2. Enable mandatory SSL (?ssl=require) and connection pooling
3. Generate secure, high-entropy database password
4. Out-of-band schema initialization: Run 'alembic upgrade head' targeted at staging DB
5. Seed synthetic persona test data (alice.e2e@medinexus.health, etc.)
6. Inject DATABASE_URL secret into Render Web Service environment
7. Deploy immutable container (ghcr.io/<owner>/medinexus-api-v2:sha-<SHA>)
8. Verify process liveness: GET /health/live (HTTP 200)
9. Verify database readiness: GET /health/ready (HTTP 200, "database": "connected")
10. Execute staging E2E integration tests and approve release
```

### G. Backup, Recovery & Data Isolation Strategy
* **Data Classification:** Staging contains ONLY synthetic test data. Zero real PHI or production patient data is ever copied into staging.
* **Deterministic Re-Seeding:** In the event of test data corruption, the staging database can be wiped and re-created deterministically from scratch in under 60 seconds using Alembic migrations and seed scripts.
* **Automated Cloud Snapshots:** Daily automated backups enabled in the cloud dashboard.
* **Credential Rotation:** Database passwords managed exclusively through Cloud Secret Manager and Render environment variables; rotated via 1-click cloud dashboard without code changes.

### H. Supported Runtime Database Environment Variables (Names ONLY)
* `DATABASE_URL` — Primary connection string (`postgresql+asyncpg://...` or `postgresql://...` with `?ssl=require`).
* `POSTGRES_SERVER` — Discrete fallback host.
* `POSTGRES_PORT` — Discrete fallback port (default: `5432`).
* `POSTGRES_DB` — Discrete fallback database name.
* `POSTGRES_USER` — Discrete fallback database user.
* `POSTGRES_PASSWORD` — Discrete fallback database password.
* `DB_ECHO` — SQL statement logging toggle (strictly `False` in staging/production).
* `SLOW_REQUEST_THRESHOLD_MS` — Query latency tracking threshold (default: `1000.0` ms).

---

## 12. Static Alembic Migration Audit & Staging Migration Rehearsal Design

### A. Static Migration Chain Inventory (11 Migrations)
The Alembic migration chain located in `backend/alembic/versions/` was statically audited without connecting to or mutating any database:

| Step | File Name | Revision ID | Down Revision | Tables Created | Columns Added | Destructive Ops |
|:---:|:---|:---:|:---:|:---:|:---:|:---:|
| 1 | `0001_initial_schema.py` | `0001` | *None (Root)* | 6 | 0 | None |
| 2 | `0002_step7_8_doctors_hospitals.py` | `0002` | `0001` | 6 | 18 | None |
| 3 | `0003_insurance_workflows.py` | `0003` | `0002` | 5 | 0 | None |
| 4 | `0004_government_healthcare.py` | `0004` | `0003` | 3 | 1 | None |
| 5 | `0005_emergency_coordination.py` | `0005` | `0004` | 6 | 0 | None |
| 6 | `0006_telemedicine_secure_communication.py` | `0006` | `0005` | 5 | 0 | None |
| 7 | `0007_ai_assistant_rag.py` | `0007` | `0006` | 4 | 0 | None *(Conditional pgvector)* |
| 8 | `0008_medical_document_ai.py` | `0008` | `0007` | 7 | 0 | None |
| 9 | `0009_step17_analytics.py` | `0009_step17_analytics` | `0008` | 6 | 0 | None *(Model catalog metadata)* |
| 10 | `0010_clinical_and_ehr_consolidation.py` | `0010_clinical_and_ehr_consolidation` | `0009_step17_analytics` | 17 | 0 | None |
| 11 | `0011_reference_catalogs_and_provenance.py` | `0011_reference_catalogs_and_provenance` | `0010_clinical_and_ehr_consolidation` | 2 | 0 | None |

### B. Offline Graph Validation Results
* **Root Revision:** `0001` (`down_revision: None`). Exactly 1 root.
* **Head Revision:** `0011_reference_catalogs_and_provenance`. Exactly 1 head.
* **Branch Count:** 0 (zero branches).
* **Merge Revisions:** 0 (zero merge revisions).
* **Chain Length:** 11 continuous revisions.
* **Dependency Continuity:** All `down_revision` pointers map 1:1 to their exact predecessors with zero gaps or dangling IDs.
* **Dialect Guards:** `0007_ai_assistant_rag.py` conditionally creates the `vector` extension and HNSW index only on PostgreSQL dialects (`bind.dialect.name == "postgresql"`), falling back cleanly on SQLite test environments.
* **Reference Metadata:** `0009_step17_analytics.py` seeds 3 prototype records into `analytics_model_registry` using parameterized `sa.text()` without hardcoded secrets or credentials.

### C. Zero-Downtime & Forward Compatibility Assessment
* **Classification:** **SAFE**
* **Assessment Details:**
  * All 11 migrations are **strictly additive**.
  * Zero tables dropped (`op.drop_table` is absent from all `upgrade()` functions).
  * Zero columns dropped (`op.drop_column` is absent from all `upgrade()` functions).
  * All added columns in `0002` and `0004` specify either `nullable=True` or a deterministic `server_default`, guaranteeing that concurrent or running older application workers will not experience insert failures.

### D. Detailed Staging Migration Procedure (Future Execution Sequence)
The following 14-step staging migration procedure must be followed when initializing a live staging environment:

```
 1. Provision isolated Supabase staging PostgreSQL project ("medinexus-staging")
 2. Retrieve staging connection URI with mandatory TLS (?ssl=require)
 3. Verify TLS transit encryption handshake
 4. Verify target host strictly matches staging project ref (never localhost)
 5. Create pre-migration backup/snapshot in cloud dashboard
 6. Run Alembic upgrade manually out-of-band via operator CLI:
    alembic upgrade head
 7. Verify migration termination at head revision (0011_reference_catalogs_and_provenance)
 8. Statically verify table creation and foreign key constraints
 9. Seed synthetic test personas only (alice.e2e@medinexus.health, dr.bob.e2e@medinexus.health)
10. Deploy immutable API container image (ghcr.io/<owner>/medinexus-api-v2:sha-<SHA>)
11. Query liveness probe: GET /health/live (HTTP 200)
12. Query readiness probe: GET /health/ready (HTTP 200, "database": "connected")
13. Execute full staging E2E test suite
14. Formal release approval sign-off
```

### E. Migration Failure & Rollback Protocol
In the event of an out-of-band migration failure on staging:
1. **Immediate Halt:** Instantly halt deployment. Do NOT launch or route traffic to application containers.
2. **Log Preservation:** Capture and archive stdout/stderr Alembic logs to diagnose the exact failed migration step.
3. **Database Quarantine:** Never connect application containers to a partially migrated database.
4. **Deterministic Recovery:** Restore the pre-migration snapshot or execute a clean reset and re-run on staging.
5. **No Revision Mutation:** Never alter or delete an already-applied migration file in version control; all corrections must be introduced via a forward-fixing migration revision.
6. **Decoupled Application Safeguard:** An application container rollback must never be substituted for a database migration rollback. Schema compatibility must be verified before rolling back container image tags.

### F. Formal Database Safety Policy
* **Startup Immutability:** Application startup code and container entrypoints NEVER execute migrations.
* **Orchestrator Decoupling:** Continuous integration and container orchestrators NEVER automatically execute migrations.
* **Manual / Out-of-Band Windows:** All database migrations are performed out-of-band during scheduled maintenance windows with explicit human approval.
* **Environment Isolation:** Development, staging, and production databases operate on physically/logically isolated infrastructure.
* **File Immutability:** Once a migration has been committed and applied to any shared environment, its revision file is strictly immutable.

### G. Task 6 Staging Provisioning Audit Status
* **Staging Database Target Verification:** Audited on 2026-11-17. Dedicated remote Supabase staging database is not yet provisioned.
* **Tooling & Credentials Audit:** Supabase CLI and staging connection credentials (staging `DATABASE_URL` / project ref) are not present in the local execution environment.
* **Safety Gate Status:** Execution stopped per Safety Rule 12 and Task 6A. No local development database modified, no substitute provider used, no migrations executed.
* **Required Prerequisites for Resuming:** User must create the staging project in the Supabase Dashboard (or provide staging connection credentials securely) before out-of-band migration execution can proceed.
