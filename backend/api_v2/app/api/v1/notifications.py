"""MediNexus AI API v2 - Notifications Domain Router.

Provides authenticated user notification listing, unread count tracking,
single notification retrieval, read-state transitions, and communication preference controls.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.notification import (
    MarkAllReadResponse,
    NotificationListResponse,
    NotificationOut,
    NotificationPreferences,
    NotificationPreferencesUpdate,
    UnreadCountResponse,
)
from app.services.notification import NotificationService

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. Notification Query & Unread Count Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "",
    response_model=NotificationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Notifications",
    description="Retrieves a paginated list of notifications strictly scoped to the authenticated user.",
)
async def list_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    unread_only: Annotated[bool, Query(description="Filter unread notifications only")] = False,
    type: Annotated[str | None, Query(description="Filter by notification type")] = None,
    channel: Annotated[str | None, Query(description="Filter by communication channel")] = None,
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> NotificationListResponse:
    """List authenticated user notifications."""
    service = NotificationService(db)
    return await service.list_notifications(
        user=current_user,
        unread_only=unread_only,
        type_=type,
        channel=channel,
        page=page,
        limit=limit,
    )


@router.get(
    "/unread-count",
    response_model=UnreadCountResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Unread Notification Count",
    description="Returns the total number of unread notifications for the calling identity.",
)
async def get_unread_count(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UnreadCountResponse:
    """Get authenticated user unread notification count."""
    service = NotificationService(db)
    return await service.get_unread_count(current_user)


# ---------------------------------------------------------------------------
# 2. Communication Preferences
# ---------------------------------------------------------------------------


@router.get(
    "/preferences",
    response_model=NotificationPreferences,
    status_code=status.HTTP_200_OK,
    summary="Get Notification Preferences",
    description="Returns communication transport preferences for the authenticated identity.",
)
async def get_preferences(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationPreferences:
    """Get communication channel preferences."""
    service = NotificationService(db)
    return await service.get_preferences(current_user)


@router.patch(
    "/preferences",
    response_model=NotificationPreferences,
    status_code=status.HTTP_200_OK,
    summary="Update Notification Preferences",
    description="Updates communication transport preferences with mass-assignment validation.",
)
async def update_preferences(
    data: NotificationPreferencesUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationPreferences:
    """Update communication channel preferences."""
    service = NotificationService(db)
    return await service.update_preferences(current_user, data)


# ---------------------------------------------------------------------------
# 3. Read-State Batch Management
# ---------------------------------------------------------------------------


@router.post(
    "/read-all",
    response_model=MarkAllReadResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark All Notifications Read (POST)",
    description="Marks all unread notifications as read for the authenticated user.",
)
async def mark_all_as_read_post(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MarkAllReadResponse:
    """Mark all unread notifications read for calling user."""
    service = NotificationService(db)
    return await service.mark_all_as_read(current_user)


@router.put(
    "/read-all",
    response_model=MarkAllReadResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark All Notifications Read (PUT)",
    description="Marks all unread notifications as read for the authenticated user (PUT convention).",
)
async def mark_all_as_read_put(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MarkAllReadResponse:
    """Mark all unread notifications read for calling user."""
    service = NotificationService(db)
    return await service.mark_all_as_read(current_user)


# ---------------------------------------------------------------------------
# 4. Single Notification Operations & Anti-IDOR
# ---------------------------------------------------------------------------


@router.get(
    "/{notification_id}",
    response_model=NotificationOut,
    status_code=status.HTTP_200_OK,
    summary="Get Single Notification",
    description="Retrieves a specific notification with strict anti-IDOR verification.",
)
async def get_notification(
    notification_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationOut:
    """Get single notification by ID."""
    service = NotificationService(db)
    return await service.get_notification(current_user, notification_id)


@router.post(
    "/{notification_id}/read",
    response_model=NotificationOut,
    status_code=status.HTTP_200_OK,
    summary="Mark Notification Read (POST)",
    description="Marks a single notification as read for the authorized owner.",
)
async def mark_notification_read_post(
    notification_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationOut:
    """Mark single notification read."""
    service = NotificationService(db)
    return await service.mark_as_read(current_user, notification_id)


@router.put(
    "/{notification_id}/read",
    response_model=NotificationOut,
    status_code=status.HTTP_200_OK,
    summary="Mark Notification Read (PUT)",
    description="Marks a single notification as read for the authorized owner (PUT convention).",
)
async def mark_notification_read_put(
    notification_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationOut:
    """Mark single notification read."""
    service = NotificationService(db)
    return await service.mark_as_read(current_user, notification_id)
