from typing import Protocol

from app.core.config import get_settings
from app.core.exceptions import AppError


class MedicalImagingProvider(Protocol):
    @property
    def configured(self) -> bool: ...

    async def analyze(self, image: bytes, mime_type: str) -> dict: ...


class DisabledMedicalImagingProvider:
    @property
    def configured(self) -> bool:
        return False

    async def analyze(self, image: bytes, mime_type: str) -> dict:
        raise AppError(
            "IMAGING_MODEL_UNAVAILABLE",
            "Medical image analysis is unavailable because no validated local model is configured",
            503,
        )


def get_medical_imaging_provider() -> MedicalImagingProvider:
    if get_settings().medical_imaging_provider.casefold() == "disabled":
        return DisabledMedicalImagingProvider()
    return DisabledMedicalImagingProvider()
