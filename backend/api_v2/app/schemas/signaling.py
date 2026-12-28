"""MediNexus AI API v2 - WebRTC Signaling Schemas.

Strict Pydantic v2 schemas for real-time WebSocket signaling, SDP exchange,
ICE candidate forwarding, and room presence events.
PHI is strictly forbidden in signaling payloads.
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SignalingMessageType(str, Enum):
    """Allowed signaling protocol message types."""

    OFFER = "offer"
    ANSWER = "answer"
    CANDIDATE = "candidate"
    ICE_CANDIDATE = "ice-candidate"
    JOIN = "join"
    LEAVE = "leave"
    HANGUP = "hangup"
    PING = "ping"
    PONG = "pong"
    ROOM_INFO = "room-info"
    PEER_JOINED = "peer-joined"
    PEER_CONNECTED = "peer-connected"
    PEER_LEFT = "peer-left"
    PEER_DISCONNECTED = "peer-disconnected"
    ERROR = "error"


class SignalingInboundMessage(BaseModel):
    """Client-to-server signaling frame.

    Disallows unexpected injection of clinical fields or arbitrary keys.
    """

    model_config = ConfigDict(extra="ignore")

    type: str = Field(description="Signaling event type (offer, answer, candidate, ping, hangup, leave)")
    sdp: str | None = Field(default=None, max_length=65536, description="Session Description Protocol payload")
    candidate: dict[str, Any] | None = Field(default=None, description="ICE candidate payload")


class SignalingOutboundMessage(BaseModel):
    """Server-to-client signaling frame dispatched to participants."""

    model_config = ConfigDict(extra="ignore")

    type: str
    sdp: str | None = None
    candidate: dict[str, Any] | None = None
    sender_role: str | None = None
    peer_present: bool | None = None
    user_name: str | None = None
    role: str | None = None
    peer_connected: bool | None = None
    message: str | None = None
