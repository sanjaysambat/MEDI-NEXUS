"""MediNexus AI API v2 - Phase 21 Persistent Background Job Queue & Worker Service.

Provides durable job queuing in PostgreSQL (with optional ARQ Redis dispatch when
JOB_QUEUE_BACKEND=arq), exponential backoff retries, Dead-Letter Queue (DLQ),
idempotency deduplication, and full observability/audit logging.
"""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis_manager import redis_manager
from app.models.audit import AuditLog
from app.models.enterprise_integration import BackgroundJob
from app.models.hospital import Hospital
from app.models.imaging import MedicalDocument
from app.models.notification import Notification
from app.models.user import Role, User
from app.schemas.enterprise_integration import (
    BackgroundJobCreateIn,
    BackgroundJobOut,
    JobProcessBatchOut,
    JobStatus,
)
from app.services.enterprise_iam import resolve_actor_hospital_scope
from app.services.notification_providers import NotificationProviderDispatcher


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class BackgroundJobService:
    """Durable background job queue with exponential backoff retries, DLQ, and idempotency."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _audit(
        self,
        actor_id: uuid.UUID | None,
        action: str,
        job_id: uuid.UUID,
        details: dict | None = None,
    ) -> None:
        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                user_id=actor_id,
                action=action,
                entity_type="background_jobs",
                entity_id=str(job_id),
                log_metadata=details or {},
            )
        )

    async def enqueue(
        self,
        actor: User | None,
        payload: BackgroundJobCreateIn,
    ) -> BackgroundJobOut:
        hospital_id = payload.hospital_id
        if actor is not None and actor.effective_role != Role.SYSTEM_ADMIN:
            _, scoped_hid = await resolve_actor_hospital_scope(self.db, actor)
            if hospital_id is not None and scoped_hid is not None and hospital_id != scoped_hid:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital background job enqueue forbidden",
                )
            hospital_id = hospital_id or scoped_hid

        if payload.idempotency_key:
            existing = await self.db.scalar(
                select(BackgroundJob).where(
                    BackgroundJob.idempotency_key == payload.idempotency_key
                )
            )
            if existing is not None:
                return BackgroundJobOut.model_validate(existing)

        job = BackgroundJob(
            id=uuid.uuid4(),
            job_type=payload.job_type.strip().upper(),
            queue_name=payload.queue_name.strip().lower(),
            idempotency_key=payload.idempotency_key,
            payload_json=payload.payload,
            status=JobStatus.PENDING.value,
            attempts=0,
            max_attempts=payload.max_attempts,
            next_run_at=_utcnow(),
            hospital_id=hospital_id,
            created_by_user_id=actor.id if actor else None,
        )
        self.db.add(job)
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            if payload.idempotency_key:
                existing = await self.db.scalar(
                    select(BackgroundJob).where(
                        BackgroundJob.idempotency_key == payload.idempotency_key
                    )
                )
                if existing is not None:
                    return BackgroundJobOut.model_validate(existing)
            raise

        await self._audit(
            actor.id if actor else None,
            "BACKGROUND_JOB_ENQUEUED",
            job.id,
            {"job_type": job.job_type, "queue": job.queue_name},
        )
        await self.db.commit()
        await self.db.refresh(job)

        # Optional ARQ/Redis queue signal when JOB_QUEUE_BACKEND=arq & Redis configured
        settings = get_settings()
        if settings.JOB_QUEUE_BACKEND == "arq":
            client = await redis_manager.get_async_client()
            if client is not None:
                try:
                    await client.lpush(f"{settings.REDIS_KEY_PREFIX}arq:jobs:{job.queue_name}", str(job.id))
                except Exception:
                    pass

        return BackgroundJobOut.model_validate(job)

    async def _execute_job(self, job: BackgroundJob) -> dict:
        jtype = job.job_type.upper()
        p = job.payload_json or {}

        if p.get("simulate_transient_failure") and job.attempts < int(p.get("fail_until_attempt", 99)):
            raise RuntimeError("Simulated transient transport failure for retry verification")

        if jtype == "NOTIFICATION_DISPATCH_RETRY":
            notif_id = uuid.UUID(str(p["notification_id"]))
            chan = str(p.get("channel", "EMAIL")).upper()
            notif = await self.db.get(Notification, notif_id)
            if not notif:
                raise RuntimeError("Target notification no longer exists")
            dlog = await NotificationProviderDispatcher(self.db).dispatch_with_tracking(
                notification_id=notif.id,
                recipient_user_id=notif.user_id,
                channel=chan,
                subject=notif.title,
                body=notif.message,
                attempt_count=job.attempts + 1,
                actor_user_id=job.created_by_user_id,
            )
            if dlog.status == "FAILED" and p.get("fail_on_provider_error", True):
                raise RuntimeError(dlog.error_summary or "Provider delivery failed")
            return {"delivery_log_id": str(dlog.id), "delivery_status": dlog.status}

        if jtype == "MEDICAL_DOCUMENT_VERIFY":
            doc_id = uuid.UUID(str(p["document_id"]))
            doc = await self.db.get(MedicalDocument, doc_id)
            if not doc:
                raise RuntimeError("MedicalDocument not found")
            return {
                "document_id": str(doc.id),
                "has_checksum": bool(doc.checksum),
                "status": doc.status,
            }

        if jtype == "OCR_DOCUMENT_PROCESS":
            from app.services.document_intelligence import DocumentIntelligenceService

            doc_id = uuid.UUID(str(p["document_id"]))
            user_id = uuid.UUID(str(p["user_id"]))
            doc = await self.db.get(MedicalDocument, doc_id)
            actor = await self.db.get(User, user_id)
            if not doc or not actor:
                raise RuntimeError("Target document or requesting user not found")
            idem = str(p.get("idempotency_key") or f"bg:{job.id}")
            ocr_job = await DocumentIntelligenceService(self.db).process_document_ocr(
                user=actor, document=doc, idempotency_key=idem
            )
            return {"medical_ai_job_id": str(ocr_job.id), "status": ocr_job.status, "stage": ocr_job.stage}

        if jtype == "ANALYTICS_SNAPSHOT_AGGREGATE":
            hosp_cnt = len((await self.db.execute(select(Hospital.id))).scalars().all())
            snapshot = {"hospital_count": hosp_cnt, "computed_at": _utcnow().isoformat()}
            redis_manager.cache_set_json("analytics:platform_snapshot", snapshot, ttl_seconds=300)
            return snapshot

        if jtype == "NOOP_TEST":
            return {"ok": True, "echo": p}

        raise ValueError(f"Unsupported background job_type '{jtype}'")

    async def process_due_jobs(self, actor: User | None = None, *, limit: int = 20) -> JobProcessBatchOut:
        if actor is not None and actor.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can trigger background job execution",
            )

        now = _utcnow()
        stmt = (
            select(BackgroundJob)
            .where(
                BackgroundJob.status.in_((JobStatus.PENDING.value, JobStatus.RETRY_WAIT.value)),
                BackgroundJob.next_run_at <= now,
            )
            .order_by(BackgroundJob.next_run_at.asc())
            .limit(limit)
        )
        # Apply SKIP LOCKED on PostgreSQL dialects
        bind = self.db.get_bind()
        if bind and bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)

        due_jobs = (await self.db.execute(stmt)).scalars().all()
        processed = completed = retried = dead_lettered = 0

        for job in due_jobs:
            processed += 1
            job.status = JobStatus.RUNNING.value
            job.started_at = _utcnow()
            job.attempts += 1
            await self.db.flush()

            try:
                result = await self._execute_job(job)
                job.status = JobStatus.COMPLETED.value
                job.completed_at = _utcnow()
                job.result_json = result
                job.last_error = None
                completed += 1
                await self._audit(
                    actor.id if actor else None,
                    "BACKGROUND_JOB_COMPLETED",
                    job.id,
                    {"attempts": job.attempts, "job_type": job.job_type},
                )
            except Exception as exc:
                err_msg = f"{type(exc).__name__}: {str(exc)[:240]}"
                job.last_error = err_msg
                if job.attempts >= job.max_attempts:
                    job.status = JobStatus.DEAD_LETTER.value
                    dead_lettered += 1
                    await self._audit(
                        actor.id if actor else None,
                        "BACKGROUND_JOB_DEAD_LETTERED",
                        job.id,
                        {"attempts": job.attempts, "error": err_msg},
                    )
                else:
                    # Exponential backoff: 5s, 10s, 20s, 40s ... capped at 1h
                    delay_secs = min(3600, 5 * (2 ** max(0, job.attempts - 1)))
                    job.status = JobStatus.RETRY_WAIT.value
                    job.next_run_at = _utcnow() + timedelta(seconds=delay_secs)
                    retried += 1
                    await self._audit(
                        actor.id if actor else None,
                        "BACKGROUND_JOB_RETRY_SCHEDULED",
                        job.id,
                        {"attempts": job.attempts, "delay_seconds": delay_secs},
                    )

        await self.db.commit()
        return JobProcessBatchOut(
            processed=processed,
            completed=completed,
            retried=retried,
            dead_lettered=dead_lettered,
        )

    async def retry_dead_letter(self, actor: User, job_id: uuid.UUID) -> BackgroundJobOut:
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin permissions required")
        job = await self.db.get(BackgroundJob, job_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Background job not found")
        if actor.effective_role != Role.SYSTEM_ADMIN:
            _, scoped_hid = await resolve_actor_hospital_scope(self.db, actor)
            if job.hospital_id != scoped_hid:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital DLQ retry forbidden")

        if job.status != JobStatus.DEAD_LETTER.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Job is in status '{job.status}', not DEAD_LETTER",
            )
        job.status = JobStatus.PENDING.value
        job.attempts = 0
        job.next_run_at = _utcnow()
        job.last_error = None
        await self._audit(actor.id, "BACKGROUND_JOB_DLQ_REQUEUED", job.id, {"job_type": job.job_type})
        await self.db.commit()
        await self.db.refresh(job)
        return BackgroundJobOut.model_validate(job)

    async def list_jobs(
        self, actor: User, *, status_filter: str | None = None, limit: int = 50
    ) -> list[BackgroundJobOut]:
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin permissions required")
        stmt = select(BackgroundJob).order_by(desc(BackgroundJob.created_at)).limit(limit)
        if actor.effective_role != Role.SYSTEM_ADMIN:
            _, scoped_hid = await resolve_actor_hospital_scope(self.db, actor)
            if not scoped_hid:
                return []
            stmt = stmt.where(BackgroundJob.hospital_id == scoped_hid)
        if status_filter:
            stmt = stmt.where(BackgroundJob.status == status_filter.strip().upper())
        rows = (await self.db.execute(stmt)).scalars().all()
        return [BackgroundJobOut.model_validate(r) for r in rows]

    async def get_job(self, actor: User, job_id: uuid.UUID) -> BackgroundJobOut:
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin permissions required")
        job = await self.db.get(BackgroundJob, job_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Background job not found")
        if actor.effective_role != Role.SYSTEM_ADMIN:
            _, scoped_hid = await resolve_actor_hospital_scope(self.db, actor)
            if job.hospital_id != scoped_hid:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital job view forbidden")
        return BackgroundJobOut.model_validate(job)
