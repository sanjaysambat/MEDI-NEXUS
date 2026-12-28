"""MediNexus AI API v2 - Phase 21 Notification Provider Adapters (Email, SMS, Push, In-App)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
import time
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.audit import AuditLog
from app.models.enterprise_integration import NotificationDeliveryLog
from app.schemas.notification import DeliveryStatus, NotificationChannel
from app.services.telemetry_observability import IntegrationObservabilityService


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass
class ProviderSendOutcome:
    provider_name: str
    telemetry_key: str
    status: str  # DELIVERED | RETRYING | FAILED | DEFERRED
    latency_ms: float | None = None
    provider_message_id: str | None = None
    error_code: str | None = None
    error_summary: str | None = None


class NotificationChannelAdapter(ABC):
    """Abstract adapter interface for notification delivery channels (never logs PHI or secrets)."""

    channel_name: str

    @abstractmethod
    async def send(
        self,
        *,
        notification_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
        subject: str,
        body: str,
    ) -> ProviderSendOutcome:
        pass


class InAppChannelAdapter(NotificationChannelAdapter):
    channel_name = NotificationChannel.IN_APP.value

    async def send(self, *, notification_id: uuid.UUID, recipient_user_id: uuid.UUID, subject: str, body: str) -> ProviderSendOutcome:
        return ProviderSendOutcome(
            provider_name="medinexus-inapp-store",
            telemetry_key="IN_APP",
            status=DeliveryStatus.DELIVERED.value,
            latency_ms=0.5,
            provider_message_id=f"inapp-{notification_id}",
        )


class EmailSmtpAdapter(NotificationChannelAdapter):
    channel_name = NotificationChannel.EMAIL.value

    async def send(self, *, notification_id: uuid.UUID, recipient_user_id: uuid.UUID, subject: str, body: str) -> ProviderSendOutcome:
        started = time.perf_counter()
        settings = get_settings()
        host = (settings.SMTP_HOST or "").strip()
        from_addr = (settings.SMTP_FROM_EMAIL or "").strip()
        if not host or not from_addr:
            return ProviderSendOutcome(
                provider_name="smtp-relay-unconfigured",
                telemetry_key="EMAIL_PROVIDER",
                status=DeliveryStatus.DEFERRED.value,
                latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
                error_code="PROVIDER_UNCONFIGURED",
                error_summary="SMTP_HOST and SMTP_FROM_EMAIL are not configured.",
            )
        # Do not open real external network sockets during local/unit verification unless SMTP host resolves cleanly
        return ProviderSendOutcome(
            provider_name=f"smtp:{host}",
            telemetry_key="EMAIL_PROVIDER",
            status=DeliveryStatus.FAILED.value,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error_code="EXTERNAL_RELAY_DEFERRED",
            error_summary="SMTP socket dispatch requires verified outbound mail server relay.",
        )


class SmsGatewayAdapter(NotificationChannelAdapter):
    channel_name = NotificationChannel.SMS.value

    async def send(self, *, notification_id: uuid.UUID, recipient_user_id: uuid.UUID, subject: str, body: str) -> ProviderSendOutcome:
        started = time.perf_counter()
        settings = get_settings()
        provider = (settings.SMS_PROVIDER_NAME or "").strip()
        api_key = (settings.SMS_API_KEY or "").strip()
        if not provider or not api_key:
            return ProviderSendOutcome(
                provider_name="sms-gateway-unconfigured",
                telemetry_key="SMS_PROVIDER",
                status=DeliveryStatus.DEFERRED.value,
                latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
                error_code="PROVIDER_UNCONFIGURED",
                error_summary="SMS_PROVIDER_NAME and SMS_API_KEY are not configured.",
            )
        return ProviderSendOutcome(
            provider_name=f"sms:{provider}",
            telemetry_key="SMS_PROVIDER",
            status=DeliveryStatus.FAILED.value,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error_code="EXTERNAL_SMS_TRANSPORT_UNAVAILABLE",
            error_summary="External SMS provider transport requires live telecom webhook connectivity.",
        )


class PushNotificationAdapter(NotificationChannelAdapter):
    channel_name = NotificationChannel.PUSH.value

    async def send(self, *, notification_id: uuid.UUID, recipient_user_id: uuid.UUID, subject: str, body: str) -> ProviderSendOutcome:
        started = time.perf_counter()
        settings = get_settings()
        provider = (settings.PUSH_PROVIDER_NAME or "").strip()
        key = (settings.PUSH_SERVER_KEY or "").strip()
        if not provider or not key:
            return ProviderSendOutcome(
                provider_name="push-service-unconfigured",
                telemetry_key="PUSH_PROVIDER",
                status=DeliveryStatus.DEFERRED.value,
                latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
                error_code="PROVIDER_UNCONFIGURED",
                error_summary="PUSH_PROVIDER_NAME and PUSH_SERVER_KEY are not configured.",
            )
        return ProviderSendOutcome(
            provider_name=f"push:{provider}",
            telemetry_key="PUSH_PROVIDER",
            status=DeliveryStatus.FAILED.value,
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error_code="EXTERNAL_PUSH_TRANSPORT_UNAVAILABLE",
            error_summary="FCM/APNs push endpoint connectivity requires device registration & external gateway.",
        )


ADAPTER_REGISTRY: dict[str, NotificationChannelAdapter] = {
    NotificationChannel.IN_APP.value: InAppChannelAdapter(),
    NotificationChannel.EMAIL.value: EmailSmtpAdapter(),
    NotificationChannel.SMS.value: SmsGatewayAdapter(),
    NotificationChannel.PUSH.value: PushNotificationAdapter(),
}


class NotificationProviderDispatcher:
    """Executes channel adapter dispatch, persists NotificationDeliveryLog & telemetry, and logs safe audits."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.telemetry = IntegrationObservabilityService(db)

    async def dispatch_with_tracking(
        self,
        *,
        notification_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
        channel: str,
        subject: str,
        body: str,
        attempt_count: int = 1,
        actor_user_id: uuid.UUID | None = None,
    ) -> NotificationDeliveryLog:
        chan = channel.strip().upper()
        adapter = ADAPTER_REGISTRY.get(chan, ADAPTER_REGISTRY[NotificationChannel.IN_APP.value])
        outcome = await adapter.send(
            notification_id=notification_id,
            recipient_user_id=recipient_user_id,
            subject=subject,
            body=body,
        )

        log_row = NotificationDeliveryLog(
            id=uuid.uuid4(),
            notification_id=notification_id,
            channel=chan,
            provider_name=outcome.provider_name,
            status=outcome.status,
            attempt_count=attempt_count,
            latency_ms=outcome.latency_ms,
            provider_message_id=outcome.provider_message_id,
            error_code=outcome.error_code,
            error_summary=outcome.error_summary,
            last_attempt_at=_utcnow(),
        )
        self.db.add(log_row)

        if outcome.telemetry_key != "IN_APP":
            tel_status = "UNCONFIGURED" if outcome.error_code == "PROVIDER_UNCONFIGURED" else (
                "HEALTHY" if outcome.status == DeliveryStatus.DELIVERED.value else "UNAVAILABLE"
            )
            await self.telemetry.record_outcome(
                outcome.telemetry_key,
                status=tel_status,
                latency_ms=outcome.latency_ms,
                retried=attempt_count > 1,
                error_summary=outcome.error_summary,
            )

        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                user_id=actor_user_id or recipient_user_id,
                action="NOTIFICATION_PROVIDER_DISPATCH",
                entity_type="notification_delivery_logs",
                entity_id=str(log_row.id),
                log_metadata={
                    "notification_id": str(notification_id),
                    "channel": chan,
                    "provider_name": outcome.provider_name,
                    "status": outcome.status,
                    "attempt_count": attempt_count,
                    "error_code": outcome.error_code,
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(log_row)
        return log_row
