"""MediNexus AI API v2 - Real-Time WebRTC Signaling Connection Manager.

Maintains in-memory signaling rooms, coordinates peer presence, and forwards
SDP offers, answers, and ICE candidates between authorized participants.
Strictly isolates rooms: zero cross-room leakage is possible.
PHI, SDP, and ICE candidate payloads are never stored or logged in audit.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import WebSocket

from app.core.logging import app_logger as logger


@dataclass
class ParticipantSession:
    """Active WebSocket participant session within a consultation room."""

    user_id: uuid.UUID
    role: str
    user_name: str
    websocket: WebSocket
    connected_at: datetime


class SignalingManager:
    """Asyncio-safe in-memory manager for real-time WebRTC consultation rooms."""

    def __init__(self) -> None:
        self._rooms: dict[str, dict[str, ParticipantSession]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        room_id: str,
        user_id: uuid.UUID,
        role: str,
        user_name: str,
        websocket: WebSocket,
    ) -> tuple[bool, ParticipantSession | None]:
        """Register participant WebSocket in room and notify peers.

        Returns (peer_present, peer_session).
        """
        user_key = str(user_id)
        async with self._lock:
            if room_id not in self._rooms:
                self._rooms[room_id] = {}

            room = self._rooms[room_id]

            # If this user already has an active connection (e.g. page refresh / reconnect),
            # close the old connection cleanly before registering new one
            old_conn = room.get(user_key)
            if old_conn is not None and old_conn.websocket != websocket:
                try:
                    await old_conn.websocket.close(code=1000, reason="Replaced by new connection")
                except Exception:
                    pass

            participant = ParticipantSession(
                user_id=user_id,
                role=role,
                user_name=user_name,
                websocket=websocket,
                connected_at=datetime.now(timezone.utc),
            )
            room[user_key] = participant

            peer = next((p for uid, p in room.items() if uid != user_key), None)
            peer_present = peer is not None

        # Send room-info to the newly connected participant
        try:
            await websocket.send_json({
                "type": "room-info",
                "peerPresent": peer_present,
                "role": role,
            })
        except Exception as exc:
            logger.warning(
                f"Failed to send room-info to participant {user_id}: {exc}",
                extra={"event_type": "signaling_error", "room_id": room_id},
            )

        # Notify existing peer if present
        if peer is not None:
            try:
                await peer.websocket.send_json({
                    "type": "peer-joined",
                    "role": role,
                    "userName": user_name,
                    "peerConnected": True,
                })
                await peer.websocket.send_json({
                    "type": "peer-connected",
                    "role": role,
                })
            except Exception as exc:
                logger.warning(
                    f"Failed to send peer-joined notification: {exc}",
                    extra={"event_type": "signaling_error", "room_id": room_id},
                )

        return peer_present, peer

    async def forward(
        self,
        room_id: str,
        sender_user_id: uuid.UUID,
        message: dict[str, Any],
    ) -> bool:
        """Forward signaling message to other authorized participant(s) in the room.

        Never logs SDP or ICE candidate payloads.
        """
        sender_key = str(sender_user_id)
        async with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return False
            peers = [p for uid, p in room.items() if uid != sender_key]

        if not peers:
            return False

        delivered = False
        for peer in peers:
            try:
                await peer.websocket.send_json(message)
                delivered = True
            except Exception as exc:
                logger.warning(
                    f"Failed to forward signaling message to peer {peer.user_id}: {exc}",
                    extra={"event_type": "signaling_forward_error", "room_id": room_id},
                )

        return delivered

    async def disconnect(
        self,
        room_id: str,
        user_id: uuid.UUID,
    ) -> None:
        """Unregister participant from room and notify remaining peer."""
        user_key = str(user_id)
        part = None
        remaining_peers: list[ParticipantSession] = []

        async with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return
            part = room.pop(user_key, None)
            if not room:
                self._rooms.pop(room_id, None)
            else:
                remaining_peers = list(room.values())

        if part is not None:
            for peer in remaining_peers:
                try:
                    await peer.websocket.send_json({
                        "type": "peer-left",
                        "role": part.role,
                    })
                    await peer.websocket.send_json({
                        "type": "peer-disconnected",
                        "role": part.role,
                    })
                except Exception:
                    pass

    async def get_participant_count(self, room_id: str) -> int:
        """Return number of active participants in room."""
        async with self._lock:
            return len(self._rooms.get(room_id, {}))

    async def has_peer(self, room_id: str, user_id: uuid.UUID) -> bool:
        """Return True if another participant is present in room."""
        async with self._lock:
            room = self._rooms.get(room_id, {})
            return any(uid != str(user_id) for uid in room.keys())


# Singleton signaling manager instance
signaling_manager = SignalingManager()
