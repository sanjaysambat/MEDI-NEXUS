from typing import Protocol

from app.core.exceptions import AppError


class TelemedicineProvider(Protocol):
    name: str
    available: bool

    async def create_session(self, session_id: str) -> str: ...

    async def generate_join_token(
        self, provider_session_id: str, user_id: str, role: str
    ) -> str: ...

    async def validate_session(self, provider_session_id: str) -> bool: ...

    async def end_session(self, provider_session_id: str) -> None: ...


class UnconfiguredTelemedicineProvider:
    name = "UNCONFIGURED"
    available = False

    async def create_session(self, session_id: str) -> str:
        raise AppError(
            "VIDEO_PROVIDER_UNAVAILABLE",
            "Secure video consultations are not configured. Use your usual care channel.",
            503,
        )

    async def generate_join_token(
        self, provider_session_id: str, user_id: str, role: str
    ) -> str:
        raise AppError(
            "VIDEO_PROVIDER_UNAVAILABLE",
            "Secure video consultations are not configured. No join link was created.",
            503,
        )

    async def validate_session(self, provider_session_id: str) -> bool:
        return False

    async def end_session(self, provider_session_id: str) -> None:
        raise AppError(
            "VIDEO_PROVIDER_UNAVAILABLE",
            "No video session is active because no video provider is configured.",
            503,
        )


def get_telemedicine_provider() -> TelemedicineProvider:
    return UnconfiguredTelemedicineProvider()
