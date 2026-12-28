"""MediNexus AI API v2 - Notifications & Communication Domain Test Suite.

Comprehensive test suite verifying Step 14:
1. Unauthenticated request rejection (HTTP 401) across all notification endpoints
2. Authenticated user notification listing with strict user boundary scoping
3. Filtering capabilities: unread-only, type filter, channel filter, pagination, sorting
4. Unread notification count endpoint accuracy and synchronization
5. Single notification retrieval with anti-IDOR enforcement (HTTP 404 anti-enumeration)
6. Single notification read-state transitions via POST and PUT (interoperability)
7. Mark all notifications read via POST and PUT (batch transition and idempotency)
8. Communication transport preferences (defaults, updates, audit logging, mass-assignment forbid)
9. Domain event emission and idempotent deduplication across all MediNexus healthcare workflows:
   - Appointments (confirmed, cancelled, reminder)
   - Prescriptions (issued, dispensed)
   - Laboratory & Diagnostics (order created, report ready, report available)
   - EHR & Medical Records (medical report ready)
   - Clinical AI (clinical alert created)
   - Insurance & Claims (claim updated, pre-auth updated)
   - Emergency & Critical Care (emergency alert created)
   - Telemedicine (session ready, started, ended, new message)
10. Honest delivery channel status abstraction (IN_APP -> DELIVERED, EMAIL/SMS/PUSH -> DEFERRED)
11. Security, anti-enumeration, PHI privacy scrubbing, and regulatory audit logging
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.notification import Notification
from app.models.user import Role, User
from app.schemas.notification import (
    DeliveryStatus,
    NotificationChannel,
    NotificationEvent,
    NotificationType,
)
from app.services.notification import NotificationDeliveryService, NotificationService


# ============================================================================
# Helpers
# ============================================================================


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and retrieve access token."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, f"Login failed for {email}: {response.text}"
    return response.json()["access_token"]


async def _seed_notification(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    type_: str = "INFO",
    title: str = "Test Notification",
    message: str = "Test notification body",
    channel: str = "IN_APP",
    is_read: bool = False,
) -> Notification:
    """Helper to seed a notification record in the test database."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    notif = Notification(
        id=uuid.uuid4(),
        user_id=user_id,
        type=type_,
        title=title,
        message=message,
        channel=channel,
        is_read=is_read,
        read_at=now if is_read else None,
        created_at=now,
        updated_at=now,
    )
    db_session.add(notif)
    await db_session.commit()
    await db_session.refresh(notif)
    return notif


# ============================================================================
# 1. AUTHENTICATION & ACCESS CONTROL (401s)
# ============================================================================


@pytest.mark.asyncio
async def test_01_unauthenticated_requests_return_401(client: AsyncClient):
    """Unauthenticated access to any notification endpoint returns HTTP 401."""
    random_id = uuid.uuid4()
    endpoints = [
        ("GET", "/api/v1/notifications", None),
        ("GET", "/api/v1/notifications/unread-count", None),
        ("GET", "/api/v1/notifications/preferences", None),
        ("PATCH", "/api/v1/notifications/preferences", {"email_enabled": False}),
        ("POST", "/api/v1/notifications/read-all", None),
        ("PUT", "/api/v1/notifications/read-all", None),
        ("GET", f"/api/v1/notifications/{random_id}", None),
        ("POST", f"/api/v1/notifications/{random_id}/read", None),
        ("PUT", f"/api/v1/notifications/{random_id}/read", None),
    ]

    for method, path, payload in endpoints:
        if method == "GET":
            res = await client.get(path)
        elif method == "POST":
            res = await client.post(path, json=payload)
        elif method == "PUT":
            res = await client.put(path, json=payload)
        elif method == "PATCH":
            res = await client.patch(path, json=payload)
        assert res.status_code == 401, f"{method} {path} expected 401, got {res.status_code}"


# ============================================================================
# 2. NOTIFICATION LISTING & FILTERING
# ============================================================================


@pytest.mark.asyncio
async def test_02_patient_lists_only_own_notifications(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Authenticated user only sees their own notifications, never another user's."""
    # Seed 2 notifications for patient 1
    await _seed_notification(db_session, seed_patient["id"], title="Patient 1 Notif 1")
    await _seed_notification(db_session, seed_patient["id"], title="Patient 1 Notif 2")

    # Seed 1 notification for patient 2
    await _seed_notification(db_session, seed_patient_two["id"], title="Patient 2 Notif 1")

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2
    assert all(item["user_id"] == str(seed_patient["id"]) for item in data["items"])


@pytest.mark.asyncio
async def test_03_unread_only_filter(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Query parameter unread_only=True returns only unread notifications."""
    await _seed_notification(db_session, seed_patient["id"], title="Unread 1", is_read=False)
    await _seed_notification(db_session, seed_patient["id"], title="Read 1", is_read=True)
    await _seed_notification(db_session, seed_patient["id"], title="Unread 2", is_read=False)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # 1. Default (all)
    all_res = await client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert all_res.status_code == 200
    assert all_res.json()["total"] == 3
    assert all_res.json()["unread_count"] == 2

    # 2. Filter unread_only=true
    unread_res = await client.get(
        "/api/v1/notifications?unread_only=true",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert unread_res.status_code == 200
    data = unread_res.json()
    assert data["total"] == 2
    assert all(item["is_read"] is False for item in data["items"])


@pytest.mark.asyncio
async def test_04_type_and_channel_filter(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Notifications can be filtered by specific notification type and delivery channel."""
    await _seed_notification(
        db_session, seed_patient["id"],
        type_="APPOINTMENT_CONFIRMED", title="Appt Confirmed", channel="IN_APP",
    )
    await _seed_notification(
        db_session, seed_patient["id"],
        type_="PRESCRIPTION_ISSUED", title="Rx Issued", channel="EMAIL",
    )
    await _seed_notification(
        db_session, seed_patient["id"],
        type_="LAB_REPORT_READY", title="Lab Ready", channel="IN_APP",
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Filter by type
    res_type = await client.get(
        "/api/v1/notifications?type=APPOINTMENT_CONFIRMED",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_type.status_code == 200
    assert res_type.json()["total"] == 1
    assert res_type.json()["items"][0]["type"] == "APPOINTMENT_CONFIRMED"

    # Filter by channel
    res_chan = await client.get(
        "/api/v1/notifications?channel=EMAIL",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_chan.status_code == 200
    assert res_chan.json()["total"] == 1
    assert res_chan.json()["items"][0]["channel"] == "EMAIL"


@pytest.mark.asyncio
async def test_05_pagination_and_ordering(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Notifications respect page and limit query parameters and return in reverse chronological order."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for i in range(5):
        notif = Notification(
            id=uuid.uuid4(),
            user_id=seed_patient["id"],
            type="INFO",
            title=f"Notification #{i}",
            message=f"Message body {i}",
            channel="IN_APP",
            is_read=False,
            created_at=now + timedelta(minutes=i),
            updated_at=now + timedelta(minutes=i),
        )
        db_session.add(notif)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Page 1, limit 2
    res_p1 = await client.get(
        "/api/v1/notifications?page=1&limit=2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_p1.status_code == 200
    d1 = res_p1.json()
    assert d1["total"] == 5
    assert len(d1["items"]) == 2
    assert d1["items"][0]["title"] == "Notification #4"  # Newest first
    assert d1["items"][1]["title"] == "Notification #3"

    # Page 2, limit 2
    res_p2 = await client.get(
        "/api/v1/notifications?page=2&limit=2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_p2.status_code == 200
    d2 = res_p2.json()
    assert len(d2["items"]) == 2
    assert d2["items"][0]["title"] == "Notification #2"
    assert d2["items"][1]["title"] == "Notification #1"


# ============================================================================
# 3. UNREAD COUNT
# ============================================================================


@pytest.mark.asyncio
async def test_06_get_unread_count_accurate(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """GET /api/v1/notifications/unread-count returns exact count of unread notifications for calling user."""
    # Patient 1 has 3 unread and 1 read
    await _seed_notification(db_session, seed_patient["id"], is_read=False)
    await _seed_notification(db_session, seed_patient["id"], is_read=False)
    await _seed_notification(db_session, seed_patient["id"], is_read=False)
    await _seed_notification(db_session, seed_patient["id"], is_read=True)

    # Patient 2 has 5 unread
    for _ in range(5):
        await _seed_notification(db_session, seed_patient_two["id"], is_read=False)

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res1 = await client.get(
        "/api/v1/notifications/unread-count",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert res1.status_code == 200
    assert res1.json()["unread_count"] == 3
    assert res1.json()["user_id"] == str(seed_patient["id"])

    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    res2 = await client.get(
        "/api/v1/notifications/unread-count",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert res2.status_code == 200
    assert res2.json()["unread_count"] == 5


# ============================================================================
# 4. SINGLE NOTIFICATION & ANTI-IDOR
# ============================================================================


@pytest.mark.asyncio
async def test_07_user_can_view_own_notification(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """User can view their own single notification and audit log is recorded."""
    notif = await _seed_notification(
        db_session, seed_patient["id"],
        title="Appointment Booking Confirmed",
        message="Your consultation is scheduled.",
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        f"/api/v1/notifications/{notif.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == str(notif.id)
    assert data["title"] == "Appointment Booking Confirmed"

    # Check audit log
    audit_q = select(AuditLog).where(
        AuditLog.action == "NOTIFICATION_VIEWED",
        AuditLog.entity_id == str(notif.id),
    )
    audit = (await db_session.execute(audit_q)).scalar_one_or_none()
    assert audit is not None


@pytest.mark.asyncio
async def test_08_cross_user_single_notification_idor_returns_404(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient A attempting to inspect Patient B's notification returns HTTP 404 (anti-enumeration)."""
    notif_b = await _seed_notification(db_session, seed_patient_two["id"], title="Confidential B")

    token_a = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        f"/api/v1/notifications/{notif_b.id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res.status_code == 404
    assert res.json()["detail"] == "Notification not found"


@pytest.mark.asyncio
async def test_09_doctor_cannot_view_patient_notification(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor cannot view patient's notification directly without authorization (HTTP 404)."""
    notif = await _seed_notification(db_session, seed_patient["id"], title="Patient Only Notice")

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get(
        f"/api/v1/notifications/{notif.id}",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_10_system_admin_can_view_notification(
    client: AsyncClient,
    seed_patient: dict,
    seed_admin: dict,
    db_session: AsyncSession,
):
    """System Administrator can view any notification for audit and compliance support."""
    notif = await _seed_notification(db_session, seed_patient["id"], title="Clinical Event Notice")

    token_admin = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get(
        f"/api/v1/notifications/{notif.id}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert res.status_code == 200
    assert res.json()["id"] == str(notif.id)


# ============================================================================
# 5. MARK AS READ (POST & PUT INTEROPERABILITY)
# ============================================================================


@pytest.mark.asyncio
async def test_11_mark_as_read_via_post(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """POST /api/v1/notifications/{id}/read marks notification read and sets read_at timestamp."""
    notif = await _seed_notification(db_session, seed_patient["id"], is_read=False)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        f"/api/v1/notifications/{notif.id}/read",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_read"] is True
    assert data["read_at"] is not None

    # Verify audit log
    audit_q = select(AuditLog).where(
        AuditLog.action == "NOTIFICATION_MARKED_READ",
        AuditLog.entity_id == str(notif.id),
    )
    audit = (await db_session.execute(audit_q)).scalar_one_or_none()
    assert audit is not None


@pytest.mark.asyncio
async def test_12_mark_as_read_via_put(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """PUT /api/v1/notifications/{id}/read marks notification read (frontend interoperability)."""
    notif = await _seed_notification(db_session, seed_patient["id"], is_read=False)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.put(
        f"/api/v1/notifications/{notif.id}/read",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["is_read"] is True


@pytest.mark.asyncio
async def test_13_mark_as_read_idempotency(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Calling mark as read repeatedly on an already-read notification is safe and idempotent."""
    notif = await _seed_notification(db_session, seed_patient["id"], is_read=False)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res1 = await client.post(
        f"/api/v1/notifications/{notif.id}/read",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 200
    read_at1 = res1.json()["read_at"]

    # Second call
    res2 = await client.post(
        f"/api/v1/notifications/{notif.id}/read",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 200
    assert res2.json()["is_read"] is True
    assert res2.json()["read_at"] == read_at1


@pytest.mark.asyncio
async def test_14_cross_user_mark_as_read_rejected_404(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient A cannot mark Patient B's notification as read (HTTP 404 anti-enumeration)."""
    notif_b = await _seed_notification(db_session, seed_patient_two["id"], is_read=False)

    token_a = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        f"/api/v1/notifications/{notif_b.id}/read",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res.status_code == 404


# ============================================================================
# 6. MARK ALL AS READ (BATCH)
# ============================================================================


@pytest.mark.asyncio
async def test_15_mark_all_as_read_via_post(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """POST /api/v1/notifications/read-all marks all unread for current user only."""
    await _seed_notification(db_session, seed_patient["id"], is_read=False)
    await _seed_notification(db_session, seed_patient["id"], is_read=False)
    await _seed_notification(db_session, seed_patient["id"], is_read=True)

    # Patient 2 notification should remain unread
    notif_p2 = await _seed_notification(db_session, seed_patient_two["id"], is_read=False)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["updated_count"] == 2
    assert data["success"] is True

    # Patient 2 notification still unread
    await db_session.refresh(notif_p2)
    assert notif_p2.is_read is False


@pytest.mark.asyncio
async def test_16_mark_all_as_read_via_put(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """PUT /api/v1/notifications/read-all works identically (frontend interoperability)."""
    await _seed_notification(db_session, seed_patient["id"], is_read=False)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.put(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["updated_count"] == 1


@pytest.mark.asyncio
async def test_17_mark_all_when_none_unread_returns_zero(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Calling mark all as read when all notifications are already read returns updated_count: 0."""
    await _seed_notification(db_session, seed_patient["id"], is_read=True)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["updated_count"] == 0


# ============================================================================
# 7. COMMUNICATION PREFERENCES
# ============================================================================


@pytest.mark.asyncio
async def test_18_get_preferences_returns_defaults(
    client: AsyncClient,
    seed_patient: dict,
):
    """GET /api/v1/notifications/preferences returns communication preferences with safe defaults."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/notifications/preferences",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["in_app_enabled"] is True
    assert data["email_enabled"] is True
    assert "defaults" in data["notice"].lower()


@pytest.mark.asyncio
async def test_19_patch_preferences_updates_and_audits(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """PATCH /api/v1/notifications/preferences updates preferences and records an audit log entry."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "email_enabled": False,
        "quiet_hours_enabled": True,
    }
    res = await client.patch(
        "/api/v1/notifications/preferences",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["email_enabled"] is False
    assert data["quiet_hours_enabled"] is True

    # Audit log check
    audit_q = select(AuditLog).where(
        AuditLog.action == "NOTIFICATION_PREFERENCES_UPDATED",
        AuditLog.user_id == seed_patient["id"],
    )
    audit = (await db_session.execute(audit_q)).scalar_one_or_none()
    assert audit is not None


# ============================================================================
# 8. MASS ASSIGNMENT & STRICT VALIDATION
# ============================================================================


@pytest.mark.asyncio
async def test_20_preferences_extra_fields_forbidden(
    client: AsyncClient,
    seed_patient: dict,
):
    """Extra unrecognized fields on preferences patch are strictly rejected with HTTP 422."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.patch(
        "/api/v1/notifications/preferences",
        headers={"Authorization": f"Bearer {token}"},
        json={"email_enabled": False, "is_admin": True},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_21_invalid_uuid_rejected(client: AsyncClient, seed_patient: dict):
    """Invalid notification UUID format returns HTTP 422."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/notifications/invalid-notif-uuid",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


# ============================================================================
# 9. RELIABILITY, DEDUPLICATION & CHANNEL DISPATCH
# ============================================================================


@pytest.mark.asyncio
async def test_22_service_idempotent_deduplication(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """NotificationService deduplicates identical domain events to prevent duplicate rows."""
    service = NotificationService(db_session)

    # 1. Create first notification
    n1 = await service.create_notification(
        recipient_user_id=seed_patient["id"],
        type_="APPOINTMENT_CONFIRMED",
        title="Appointment Confirmed",
        message="Your appointment is confirmed for tomorrow [APPT-9988].",
        channel="IN_APP",
        entity_id="APPT-9988",
        deduplicate=True,
    )
    assert n1.id is not None

    # 2. Repeated dispatch with identical entity_id
    n2 = await service.create_notification(
        recipient_user_id=seed_patient["id"],
        type_="APPOINTMENT_CONFIRMED",
        title="Appointment Confirmed",
        message="Your appointment is confirmed for tomorrow [APPT-9988].",
        channel="IN_APP",
        entity_id="APPT-9988",
        deduplicate=True,
    )
    assert n1.id == n2.id

    # Verify only 1 row exists in DB
    q = select(Notification).where(Notification.user_id == seed_patient["id"])
    rows = (await db_session.execute(q)).scalars().all()
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_23_delivery_channels_honest_status(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Delivery abstraction returns DELIVERED for in-app and DEFERRED for unconfigured external transports."""
    service = NotificationService(db_session)

    # 1. In-App delivery
    res_in_app = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.SYSTEM.value,
            recipient_user_id=seed_patient["id"],
            title="System Alert",
            message="Platform maintenance scheduled.",
            channel=NotificationChannel.IN_APP.value,
        )
    )
    assert res_in_app.status == DeliveryStatus.DELIVERED.value
    assert res_in_app.channel == "IN_APP"

    # 2. Email delivery (deferred)
    res_email = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.SYSTEM.value,
            recipient_user_id=seed_patient["id"],
            title="Email Summary",
            message="Weekly health digest.",
            channel=NotificationChannel.EMAIL.value,
        )
    )
    assert res_email.status == DeliveryStatus.DEFERRED.value
    assert "deferred" in res_email.notice.lower()

    # 3. SMS delivery (deferred)
    res_sms = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.SYSTEM.value,
            recipient_user_id=seed_patient["id"],
            title="SMS Code",
            message="Verification code.",
            channel=NotificationChannel.SMS.value,
        )
    )
    assert res_sms.status == DeliveryStatus.DEFERRED.value

    # 4. Push delivery (deferred)
    res_push = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.SYSTEM.value,
            recipient_user_id=seed_patient["id"],
            title="Mobile Push",
            message="New alert.",
            channel=NotificationChannel.PUSH.value,
        )
    )
    assert res_push.status == DeliveryStatus.DEFERRED.value


# ============================================================================
# 10. DOMAIN EVENT INTEGRATIONS
# ============================================================================


@pytest.mark.asyncio
async def test_24_appointment_confirmed_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Appointment confirmed domain event emits and persists notification."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.APPOINTMENT_CONFIRMED.value,
            recipient_user_id=seed_patient["id"],
            title="Appointment Confirmed",
            message="Your consultation slot with Dr. Gregory House is confirmed.",
            entity_type="appointment",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value

    notif = await db_session.get(Notification, res.notification_id)
    assert notif.type == "APPOINTMENT_CONFIRMED"
    assert notif.user_id == seed_patient["id"]


@pytest.mark.asyncio
async def test_25_appointment_cancelled_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Appointment cancelled domain event emits and persists notification."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.APPOINTMENT_CANCELLED.value,
            recipient_user_id=seed_patient["id"],
            title="Appointment Cancelled",
            message="Your scheduled consultation has been cancelled.",
            entity_type="appointment",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_26_appointment_reminder_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Appointment reminder domain event emits and persists notification."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.APPOINTMENT_REMINDER.value,
            recipient_user_id=seed_patient["id"],
            title="Appointment Reminder",
            message="Upcoming video consultation in 15 minutes.",
            entity_type="appointment",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_27_prescription_issued_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Prescription issued event emits safe, non-PHI notification."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.PRESCRIPTION_ISSUED.value,
            recipient_user_id=seed_patient["id"],
            title="New Prescription Issued",
            message="Dr. Gregory House has issued a new prescription in your medical profile.",
            entity_type="prescription",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value
    notif = await db_session.get(Notification, res.notification_id)
    assert "prescription" in notif.message.lower()


@pytest.mark.asyncio
async def test_28_prescription_dispensed_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Prescription dispensed event notifies patient."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.PRESCRIPTION_DISPENSED.value,
            recipient_user_id=seed_patient["id"],
            title="Prescription Dispensed",
            message="Your medication order has been fulfilled by Central Pharmacy.",
            entity_type="prescription",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_29_lab_order_created_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Laboratory order created event informs patient of upcoming test requirements."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.LAB_ORDER_CREATED.value,
            recipient_user_id=seed_patient["id"],
            title="Laboratory Diagnostic Order Created",
            message="A requisition for diagnostic testing has been submitted by your clinician.",
            entity_type="lab_order",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_30_lab_report_ready_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Laboratory report ready event informs patient without leaking raw results in notification."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.LAB_REPORT_READY.value,
            recipient_user_id=seed_patient["id"],
            title="Laboratory Results Available",
            message="Your verified laboratory findings from Metropolis Diagnostics are available.",
            entity_type="diagnostic_report",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_31_medical_report_ready_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """EHR medical report ready event notifies patient of updated record."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.MEDICAL_REPORT_READY.value,
            recipient_user_id=seed_patient["id"],
            title="Medical Record Updated",
            message="A new clinical consultation report has been added to your electronic health record.",
            entity_type="medical_record",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_32_clinical_alert_created_event(
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """Clinical AI decision support alert informs clinician."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.CLINICAL_ALERT_CREATED.value,
            recipient_user_id=seed_doctor["id"],
            title="Clinical Safety Alert",
            message="Decision support flagged a medication contraindication for your review.",
            entity_type="clinical_alert",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_33_insurance_claim_updated_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Insurance claim status update event notifies claimant."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.INSURANCE_CLAIM_UPDATED.value,
            recipient_user_id=seed_patient["id"],
            title="Insurance Claim Status Updated",
            message="Your healthcare insurance claim adjudication status has been updated.",
            entity_type="insurance_claim",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_34_insurance_preauth_updated_event(
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """Insurance pre-authorization decision event notifies practitioner."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.INSURANCE_PREAUTH_UPDATED.value,
            recipient_user_id=seed_doctor["id"],
            title="Pre-Authorization Decision",
            message="The pre-authorization request for your patient has been approved.",
            entity_type="insurance_pre_authorization",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_35_emergency_alert_created_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Emergency break-glass access event notifies patient of chart access."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.EMERGENCY_ALERT_CREATED.value,
            recipient_user_id=seed_patient["id"],
            title="Emergency Chart Access Alert",
            message="An emergency break-glass grant was activated for critical medical care.",
            entity_type="emergency_access_grant",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_36_telemedicine_session_ready_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Telemedicine waiting room ready event notifies patient."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.TELEMEDICINE_SESSION_READY.value,
            recipient_user_id=seed_patient["id"],
            title="Telemedicine Consultation Ready",
            message="Your video consultation room is open. Click to join the waiting room.",
            entity_type="telemedicine_session",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_37_telemedicine_session_started_event(
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """Telemedicine session started event notifies participant."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.TELEMEDICINE_SESSION_STARTED.value,
            recipient_user_id=seed_doctor["id"],
            title="Patient Entered Consultation Room",
            message="The patient has joined the video consultation room.",
            entity_type="telemedicine_session",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_38_telemedicine_session_ended_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Telemedicine session concluded event notifies participant."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.TELEMEDICINE_SESSION_ENDED.value,
            recipient_user_id=seed_patient["id"],
            title="Consultation Concluded",
            message="Your video consultation has concluded. Notes and follow-ups are being prepared.",
            entity_type="telemedicine_session",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


@pytest.mark.asyncio
async def test_39_new_consultation_message_event(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """New consultation chat message event notifies recipient without exposing raw text in notification body."""
    service = NotificationService(db_session)
    res = await service.emit_event(
        NotificationEvent(
            event_type=NotificationType.NEW_CONSULTATION_MESSAGE.value,
            recipient_user_id=seed_patient["id"],
            title="New Consultation Message",
            message="You received a new message in your consultation chat thread.",
            entity_type="telemedicine_conversation",
            entity_id=str(uuid.uuid4()),
        )
    )
    assert res.status == DeliveryStatus.DELIVERED.value


# ============================================================================
# 11. PRIVACY & PHI SAFEGUARDS
# ============================================================================


@pytest.mark.asyncio
async def test_40_notification_audit_never_logs_raw_clinical_data(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Regulatory Compliance: Dispatch audit logs NEVER serialize raw PHI or clinical notes."""
    service = NotificationService(db_session)

    clinical_secret = "GENETIC_MUTATION_CONFIDENTIAL_CLINICAL_DIAGNOSIS_7766"
    await service.create_notification(
        recipient_user_id=seed_patient["id"],
        type_="INFO",
        title="Laboratory Update",
        message=f"Results are ready. Code: {clinical_secret}",
        entity_type="diagnostic_report",
        entity_id="REPORT-1234",
    )

    # Check all audit logs for secret
    audits_q = select(AuditLog).where(AuditLog.action == "NOTIFICATION_DISPATCHED")
    audits = (await db_session.execute(audits_q)).scalars().all()
    assert len(audits) >= 1
    for a in audits:
        meta_str = str(a.log_metadata or "")
        assert clinical_secret not in meta_str


@pytest.mark.asyncio
async def test_41_doctor_lists_only_doctor_notifications(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor listing shows only notifications addressed to the doctor, never patient notifications."""
    await _seed_notification(db_session, seed_patient["id"], title="Patient Confidential Alert")
    await _seed_notification(db_session, seed_doctor["id"], title="Doctor Clinical Schedule Update")

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["title"] == "Doctor Clinical Schedule Update"


@pytest.mark.asyncio
async def test_42_empty_notifications_list(
    client: AsyncClient,
    seed_patient: dict,
):
    """User with no notifications receives an empty items list and 0 unread count."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 0
    assert data["items"] == []
    assert data["unread_count"] == 0


@pytest.mark.asyncio
async def test_43_notification_create_internal_entity_link(
    db_session: AsyncSession,
    seed_patient: dict,
):
    """NotificationService supports direct creation with entity linkage."""
    service = NotificationService(db_session)
    notif = await service.create_notification(
        recipient_user_id=seed_patient["id"],
        type_="INFO",
        title="Direct Notification",
        message="Message linked to diagnosis [DIAG-55].",
        channel="IN_APP",
        entity_type="diagnosis",
        entity_id="DIAG-55",
        deduplicate=False,
    )
    assert notif.id is not None
    assert notif.title == "Direct Notification"


@pytest.mark.asyncio
async def test_44_read_all_only_affects_unread(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Mark all read preserves previously read timestamps on already-read records."""
    past_time = datetime(2025, 1, 1, 10, 0, 0)
    notif_read = Notification(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        type="INFO",
        title="Already Read",
        message="Old message",
        channel="IN_APP",
        is_read=True,
        read_at=past_time,
        created_at=past_time,
        updated_at=past_time,
    )
    db_session.add(notif_read)
    await _seed_notification(db_session, seed_patient["id"], title="Unread Notice", is_read=False)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["updated_count"] == 1

    await db_session.refresh(notif_read)
    assert notif_read.read_at == past_time


@pytest.mark.asyncio
async def test_45_doctor_mark_all_read(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor user can mark all doctor notifications as read."""
    await _seed_notification(db_session, seed_doctor["id"], title="Doc Alert 1", is_read=False)
    await _seed_notification(db_session, seed_doctor["id"], title="Doc Alert 2", is_read=False)

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.put(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["updated_count"] == 2
