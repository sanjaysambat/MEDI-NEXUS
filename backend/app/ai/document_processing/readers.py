from dataclasses import dataclass
from io import BytesIO

import pypdfium2 as pdfium

from app.ai.document_processing.ocr import OCRPage, OCRProvider, image_from_bytes
from app.core.exceptions import AppError

MAX_PDF_PAGES = 25
MAX_EXTRACTED_CHARS = 250_000


@dataclass(frozen=True)
class DocumentText:
    pages: list[OCRPage]
    engine: str
    warnings: list[str]

    @property
    def text(self) -> str:
        return "\n\n".join(page.text for page in self.pages if page.text.strip())[
            :MAX_EXTRACTED_CHARS
        ]

    @property
    def confidence(self) -> float | None:
        values = [page.confidence for page in self.pages if page.confidence is not None]
        return sum(values) / len(values) if values else None


def extract_document(data: bytes, mime_type: str, provider: OCRProvider) -> DocumentText:
    if mime_type == "application/pdf":
        return _extract_pdf(data, provider)
    if mime_type.startswith("image/"):
        page = provider.recognize(image_from_bytes(data), 1)
        return _aggregate([page], [])
    if mime_type == "text/plain":
        try:
            text = data.decode("utf-8-sig")[:MAX_EXTRACTED_CHARS]
        except UnicodeDecodeError:
            raise AppError("INVALID_TEXT_DOCUMENT", "The text file encoding is not supported", 422) from None
        return _aggregate([OCRPage(1, text, None, "plain-text", [])], [])
    raise AppError("UNSUPPORTED_DOCUMENT_TYPE", "This document type is not supported", 415)


def _extract_pdf(data: bytes, provider: OCRProvider) -> DocumentText:
    try:
        document = pdfium.PdfDocument(BytesIO(data))
    except (ValueError, RuntimeError, TypeError):
        raise AppError("INVALID_PDF", "The PDF document could not be opened", 422) from None
    if len(document) < 1 or len(document) > MAX_PDF_PAGES:
        document.close()
        raise AppError("PDF_PAGE_LIMIT", "PDF documents must contain between 1 and 25 pages", 413)

    pages: list[OCRPage] = []
    try:
        for index in range(len(document)):
            page = document[index]
            text_page = page.get_textpage()
            try:
                text = text_page.get_text_range().strip()
                if text:
                    pages.append(OCRPage(index + 1, text[:20_000], None, "pdfium-text", []))
                    continue
                if not provider.available:
                    raise AppError(
                        "OCR_PROVIDER_UNAVAILABLE",
                        "This scanned page requires a configured local OCR engine",
                        503,
                    )
                try:
                    image = page.render(scale=1.5).to_pil()
                    pages.append(provider.recognize(image, index + 1))
                except AppError:
                    raise
                except (OSError, RuntimeError, ValueError):
                    raise AppError(
                        "PDF_PAGE_PROCESSING_FAILED", "A PDF page could not be processed", 422
                    ) from None
            finally:
                text_page.close()
                page.close()
    finally:
        document.close()
    return _aggregate(pages, [])


def _aggregate(pages: list[OCRPage], warnings: list[str]) -> DocumentText:
    for page in pages:
        if page.confidence is not None and page.confidence < 0.5:
            warnings.append(f"LOW_CONFIDENCE_PAGE:{page.page_number}")
    engines = sorted({page.engine for page in pages})
    return DocumentText(pages, engines[0] if len(engines) == 1 else "mixed", warnings)
