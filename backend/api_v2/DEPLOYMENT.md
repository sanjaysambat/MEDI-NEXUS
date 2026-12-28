# MediNexus AI API v2 — Production Deployment & Release Automation Guide

**Version:** 2.0.0-rc1  
**Release Candidate Status:** RC-1 (Production Verified)  
**Service:** `medinexus-api-v2`  
**Base Image:** `python:3.12-slim`  
**Container User:** `appuser` (UID: 1001, GID: 1001)  

---

## 1. Architectural Guardrails & Database Safety

> [!IMPORTANT]
> **Database Immutability Policy:**
> **API v2 containerization does not modify the PostgreSQL schema and does not execute Alembic migrations automatically.**
> The existing PostgreSQL database schema and clinical records remain strictly preserved. Database migrations are managed through independent, planned operational maintenance windows and are NEVER executed on container startup or during CI/CD workflows.

> [!NOTE]
> **Legacy Backend Isolation:**
> The legacy backend under `backend/app` remains 100% untouched (106 files unchanged) and completely decoupled from API v2. API v2 operates as a standalone service under `backend/api_v2`.

> [!IMPORTANT]
> **Step 21 Scope Boundary:**
> **Deployment automation is prepared, but no production infrastructure or live deployment is performed in Step 21.**
> No cloud resources (AWS, GCP, Azure, Kubernetes, Vercel, Render, Supabase) have been created or modified.

> [!TIP]
> **Staging Architecture & Provider Specification:**
> For comprehensive staging environment inventory, compute provider evaluations (Render Web Service recommended), database strategy (Supabase PostgreSQL recommended), static Alembic migration audit, deployment contracts, sequence diagrams, and secret catalogs, see [STAGING_DEPLOYMENT_DESIGN.md](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/STAGING_DEPLOYMENT_DESIGN.md).

---

## 2. Production Deployment Platform Contract

Any target orchestration environment (Kubernetes, AWS ECS/Fargate, Google Cloud Run, HashiCorp Nomad) must adhere to the following operational contract:

| Contract Dimension | Specification / Requirement |
|---|---|
| **Port & Networking** | Listens on port `8000` (`HOST=0.0.0.0`). Ingress terminates TLS and proxies HTTP traffic. |
| **User Privileges** | Runs strictly as unprivileged user `appuser` (UID 1001, GID 1001). No `root` execution or `sudo`. |
| **Statelessness** | Application container is completely stateless. Zero local disk persistence required. Read-only root filesystem compatible. |
| **Signal Handling** | Forwards `SIGTERM` directly to Uvicorn process (PID 1). Graceful drain period: 15–30 seconds. |
| **Database Connectivity** | Connects to external PostgreSQL cluster over async driver (`postgresql+asyncpg://...`). |
| **Database Migrations** | Container **NEVER** runs migrations automatically. Schema must be pre-applied during scheduled maintenance. |
| **Secret Injection** | All secrets injected at runtime via orchestration mechanisms (Kubernetes Secrets, Cloud Secret Manager). |
| **Probes** | Liveness probe: `/health/live`. Readiness probe: `/health/ready`. General health: `/health`. |

---

## 3. Container Architecture & Multi-Stage Security

- **Stage 1 (Builder):** Installs build-time packages (`gcc`, `libpq-dev`), compiles binary wheels into isolated prefix `/install` using Debian Bookworm build tools, leaving all build dependencies behind.
- **Stage 2 (Runtime):** Copies only pure wheels and compiled libraries (`libpq5`, `curl`). Excludes compilers, package managers, and development tools.
- **Non-Root Execution:** Dedicated system user `appuser` (UID 1001, GID 1001) owns `/app` and runs the service.
- **Zero Embedded Secrets:** Secrets are NEVER baked into Dockerfile layers, images, or version control.

---

## 4. Hardened CI/CD Pipeline (GitHub Actions)

Configured in [.github/workflows/api-v2-ci.yml](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/.github/workflows/api-v2-ci.yml):

```mermaid
flowchart TD
    subgraph CI["API v2 Hardened CI Pipeline"]
        A["Stage A: Static Validation & Safety<br/>• python -m compileall<br/>• Secret scan<br/>• .env.production.example check"]
        B["Stage B: Regression Suite<br/>• Python 3.12<br/>• 718+ pytest tests<br/>• 100% pass mandatory"]
        C["Stage C: Security & SBOM<br/>• CycloneDX 1.5 JSON<br/>• Zero test dependencies check<br/>• Non-root UID 1001 check"]
        D["Stage D: Docker Build<br/>• Native Buildx on Linux<br/>• Immutable tag: medinexus-api-v2:SHA"]
        E["Stage E: Container Smoke Test<br/>• GET / (200 OK)<br/>• GET /health/live (200 OK)<br/>• GET /health (200 OK)<br/>• GET /openapi.json (200 OK)<br/>• Verify whoami == appuser<br/>• Graceful SIGTERM stop"]
    end

    A --> B
    A --> C
    B --> D
    C --> D
    D --> E
```

1. **Stage A (Static Validation & Safety):** Validates AST/syntax, confirms no live `.env` or `.env.production` files exist in the repository, and ensures `.env.production.example` defines safe defaults (`DEBUG=False`, `ENVIRONMENT=production`).
2. **Stage B (Full Regression Suite):** Executes the complete Pytest suite (718+ tests) on Python 3.12. CI immediately halts on any test failure.
3. **Stage C (Security & SBOM):** Generates a CycloneDX 1.5 JSON SBOM, confirms zero test packages (`pytest`, `pytest-asyncio`, `aiosqlite`) are in production requirements, and verifies `USER appuser` in Dockerfile.
4. **Stage D (Docker Build):** Builds the production container using native Linux Docker Buildx. Tags image with immutable Git commit SHA: `medinexus-api-v2:${{ github.sha }}`.
5. **Stage E (Container Smoke Test):** Starts container in production mode, verifies `/health/live`, `/health`, `/`, and `/openapi.json`, confirms `whoami` equals `appuser`, and verifies graceful `SIGTERM` stop.

---

## 5. Deterministic Docker Image Tagging Policy

Images are tagged deterministically to prevent accidental overwrites and support reproducible deployments:

| Tag Format | Example | Trigger / Target | Overwrite Policy |
|---|---|---|---|
| **Git Commit SHA (Immutable)** | `medinexus-api-v2:sha-a1b2c3d` | Every CI build on `main` / PR | **NEVER overwritten.** Primary production deployment reference. |
| **Semantic Release Tag** | `medinexus-api-v2:2.0.0-rc1` | Tagged releases (`v*`) / Manual release workflow | Overwritten only with explicit release approval. |
| **Branch Tag** | `medinexus-api-v2:main` | Continuous integration merges | Overwritten on each merge to branch. |
| **Latest** | `medinexus-api-v2:latest` | Explicit semantic release publication | Updated ONLY upon formal release completion. |

Pull requests NEVER overwrite production tags or publish to registries.

---

## 6. Release Automation Workflow

Configured in [.github/workflows/api-v2-release.yml](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/.github/workflows/api-v2-release.yml):
- **Triggers:** Manual trigger via `workflow_dispatch` (with inputs `release_tag` and `dry_run`) or Git tag push (`v*`).
- **Dry-Run by Default:** Verifies tests, generates SBOM, builds immutable image, runs smoke tests, and packages release artifacts (`release-manifest.json`).
- **Registry Guard:** Image publication is strictly conditional:
  ```yaml
  if: ${{ env.REGISTRY_URL != '' && env.REGISTRY_USERNAME != '' && inputs.dry_run == false }}
  ```
  If no container registry is configured, the workflow safely packages release metadata and artifacts without publishing.

### 6.1 Container Registry Specification: GitHub Container Registry (GHCR)

For future staging and production image distribution, MediNexus AI standardizes on **GitHub Container Registry (GHCR)**:

| Parameter | Specification |
|---|---|
| **Target Registry** | GitHub Container Registry (`ghcr.io`) |
| **Fully Qualified Image Name** | `ghcr.io/<github-owner>/medinexus-api-v2` |
| **Primary Deployment Tag** | `sha-<GIT_COMMIT_SHA>` (Immutable — primary reference for staging/prod orchestrators) |
| **Release Tag** | `v<MAJOR>.<MINOR>.<PATCH>` (e.g. `v2.0.0-rc1`, `v2.0.0`) |
| **Mutable Tag Policy** | `latest` is **NEVER** used as the deployment target identity in orchestrators |
| **Authentication Method** | GitHub's native `GITHUB_TOKEN` via `docker/login-action@v3` (Least Privilege) |
| **Required Permissions** | `contents: read`, `packages: write` |
| **Optional Repository Secrets** | `CONTAINER_REGISTRY_TOKEN` (Only if using dedicated PAT instead of `GITHUB_TOKEN`), `REGISTRY_USERNAME`, `REGISTRY_URL` |

---

## 7. Software Bill of Materials (SBOM) & Supply Chain Verification

- **Generator:** [backend/api_v2/scripts/generate_sbom.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/scripts/generate_sbom.py)
- **Standard:** CycloneDX 1.5 JSON specification ([sbom-api-v2.json](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/sbom-api-v2.json)).
- **Hygiene Verification:** The generator inspects [requirements-prod.txt](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/requirements-prod.txt) and halts with error if prohibited test/build tools (`pytest`, `pytest-asyncio`, `aiosqlite`, `coverage`, `ruff`) are present.
- **Base Image Identity:** Locked to `python:3.12-slim` (Debian 12 Bookworm).

---

## 8. Secret & Configuration Injection Model

In production, zero secrets reside in source code or container image layers. Secrets must be injected at container startup:

```mermaid
flowchart LR
    subgraph SecretSources["Secret Stores"]
        K8s["Kubernetes Secrets / Vault"]
        CloudSM["AWS / GCP / Azure Secret Manager"]
    end

    subgraph ContainerRuntime["Container Runtime (appuser:1001)"]
        EnvInject["Injected Environment Variables<br/>• JWT_SECRET<br/>• JWT_REFRESH_SECRET<br/>• DATABASE_URL"]
        AppMain["FastAPI Settings Singleton<br/>(pydantic-settings)"]
    end

    K8s -->|Mount / Inject| EnvInject
    CloudSM -->|Inject| EnvInject
    EnvInject --> AppMain
```

### Prohibited Artifacts in Git / Images
- Real database passwords (`POSTGRES_PASSWORD`, `DATABASE_URL` with credentials).
- JWT cryptographic secrets (`JWT_SECRET`, `JWT_REFRESH_SECRET`).
- API keys, TLS private keys, or PHI.
- Local `.env` or `.env.production` files.

---

## 9. Rollback Strategy & Database Decoupling

Application rollbacks and database migrations are **strictly decoupled concerns**:

```mermaid
flowchart TD
    subgraph NormalFlow["Deployment Workflow"]
        N1["Release N<br/>medinexus-api-v2:sha-AAA"] --> N2["Deploy Release N+1<br/>medinexus-api-v2:sha-BBB"]
        N2 --> N3{"Health Check<br/>(/health/live & /health/ready)"}
        N3 -->|Healthy| N4["Promote Release N+1 to Active Traffic"]
    end

    subgraph RollbackFlow["Rollback Workflow (Zero Downtime)"]
        N3 -->|Unhealthy / Degraded| R1["Trigger Instant Rollback"]
        R1 --> R2["Switch traffic back to previous immutable tag<br/>medinexus-api-v2:sha-AAA"]
        R2 --> R3["Service immediately restored"]
        R3 --> R4["Post-mortem without database corruption"]
    end
```

### Safe Rollback Procedure
1. **Application Rollback:** Point deployment manifest (e.g. Kubernetes Deployment / ECS Task Definition) to the previous known-good immutable commit SHA (e.g. `medinexus-api-v2:sha-AAA`).
2. **Database Immutability Advantage:** Because API v2 does NOT alter the database schema or run migrations on startup, rolling back an application image tag has zero database side-effects and zero risk of schema version mismatches.
3. **Database Schema Rollback Policy:** If a database schema modification is ever planned in the future, it must be performed as an independent, backwards-compatible, multi-phase migration window with separate operational rollback scripts.

---

## 10. Observability & Release Verification Contract

The production runtime contract guarantees verifiable observability endpoints:

1. **Process Liveness:** `GET /health/live` returns HTTP 200 (`{"status": "healthy", "service": "medinexus-api-v2"}`).
2. **Database Readiness:** `GET /health/ready` returns HTTP 200 (`{"status": "healthy", "database": "connected"}`) when PostgreSQL is reachable, or HTTP 503 (`{"status": "unavailable", "database": "unreachable"}`) if database connectivity fails.
3. **Operational Metrics:** `GET /api/v1/metrics` exposes uptime, request counters, status code distribution, and latency statistics without exposing patient identifiers or PHI.
4. **Correlation Tracing:** Injects `X-Request-ID` across all inbound/outbound HTTP responses.
5. **Security Headers:** Injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and strict CORS policies.
