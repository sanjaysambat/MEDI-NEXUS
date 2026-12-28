import logging
import shutil
from dataclasses import dataclass
from io import BytesIO
from typing import Protocol

from PIL import Image, ImageEnhance, ImageOps

from app.core.config import get_settings
from app.core.exceptions import AppError

log = logging.getLogger("medinexus.medical_ocr")


@dataclass(frozen=True)
class OCRPage:
    page_number: int
    text: str
    confidence: float | None
    engine: str
    regions: list[dict]


class OCRProvider(Protocol):
    @property
    def available(self) -> bool: ...

    def recognize(self, image: Image.Image, page_number: int) -> OCRPage: ...


class TesseractOCRProvider:
    @property
    def available(self) -> bool:
        settings = get_settings()
        return settings.ocr_provider.casefold() == "tesseract" and bool(
            shutil.which(settings.tesseract_cmd)
        )

    def recognize(self, image: Image.Image, page_number: int) -> OCRPage:
        if not self.available:
            raise AppError(
                "OCR_PROVIDER_UNAVAILABLE",
                "OCR is unavailable because no local OCR engine is configured",
                503,
            )
        try:
            import pytesseract
            from pytesseract import Output

            executable = shutil.which(get_settings().tesseract_cmd)
            if executable is None:
                raise AppError(
                    "OCR_PROVIDER_UNAVAILABLE",
                    "OCR is unavailable because no local OCR engine is configured",
                    503,
                )
            pytesseract.pytesseract.tesseract_cmd = executable
            processed = ImageOps.grayscale(image)
            processed = ImageEnhance.Contrast(processed).enhance(1.5)
            lang = get_settings().ocr_language
            text = pytesseract.image_to_string(processed, lang=lang, config="--psm 6").strip()
            data = pytesseract.image_to_data(
                processed,
                lang=lang,
                config="--psm 6",
                output_type=Output.DICT,
            )
        except AppError:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            log.warning("Configured local OCR engine failed: %s", type(exc).__name__)
            raise AppError("OCR_PROCESSING_FAILED", "The document could not be read", 422) from None

        regions: list[dict] = []
        confidences: list[float] = []
        for index, token in enumerate(data.get("text", [])):
            value = token.strip()
            if not value:
                continue
            try:
                confidence = float(data["conf"][index])
            except (KeyError, TypeError, ValueError, IndexError):
                confidence = -1
            if confidence >= 0:
                confidences.append(confidence / 100.0)
            regions.append(
                {
                    "text": value[:200],
                    "confidence": confidence / 100.0 if confidence >= 0 else None,
                    "box": {
                        "x": int(data["left"][index]),
                        "y": int(data["top"][index]),
                        "width": int(data["width"][index]),
                        "height": int(data["height"][index]),
                    },
                }
            )
            if len(regions) >= 2000:
                break
        mean_confidence = sum(confidences) / len(confidences) if confidences else None
        return OCRPage(page_number, text, mean_confidence, "tesseract", regions)


def image_from_bytes(data: bytes) -> Image.Image:
    try:
        image = Image.open(BytesIO(data))
        if image.width * image.height > 40_000_000:
            raise AppError("IMAGE_TOO_LARGE", "The image dimensions exceed the processing limit", 413)
        image.load()
        return image.convert("RGB")
    except AppError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, ValueError):
        raise AppError("INVALID_IMAGE", "The image could not be safely decoded", 422) from None
