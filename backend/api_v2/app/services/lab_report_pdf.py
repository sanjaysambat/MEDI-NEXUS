"""MediNexus AI API v2 - Laboratory PDF Report Generator & Cryptographic Integrity Utilities.

Generates clean, structured medical diagnostic PDF reports from persisted database records
and provides SHA-256 + server-keyed HMAC-SHA256 tamper-detection sealing and verification.

IMPORTANT DISTINCTION:
This module provides server-keyed HMAC-SHA256 cryptographic integrity sealing and SHA-256
content digests to detect any alteration to finalized test data or PDF bytes.
Certificate-based X.509/PKI legal digital signatures (PAdES) are NOT configured in the
current environment and are transparently disclosed as deferred/not connected.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import uuid
import zlib

from app.core.config import get_settings

SIGNATURE_SCHEME_LABEL = "HMAC-SHA256-INTEGRITY-SEAL"
SIGNATURE_SCHEME_NOTICE = (
    "Server-keyed HMAC-SHA256 integrity seal and SHA-256 digest verification. "
    "Not an X.509/PKI legal digital signature."
)

_SPECIMEN_RE = re.compile(r"\[SPECIMEN:\s*([^|\]]+?)(?:\s*\|\s*Notes:\s*([^\]]*))?\]")
_APPOINTMENT_RE = re.compile(r"\[APPOINTMENT_ID:([0-9a-fA-F-]{36})\]")
_TAG_PATTERNS = {
    "order_id": re.compile(r"\[LAB_ORDER_ID:([0-9a-fA-F-]{36})\]"),
    "data_sha256": re.compile(r"\[DATA_SHA256:([0-9a-fA-F]{64})\]"),
    "pdf_sha256": re.compile(r"\[PDF_SHA256:([0-9a-fA-F]{64})\]"),
    "hmac_seal": re.compile(r"\[HMAC_SEAL:([0-9a-fA-F]{64})\]"),
}


@dataclass(frozen=True)
class SpecimenSummary:
    """Structured specimen information extracted from persisted order records."""

    recorded: bool
    specimen_reference: str
    specimen_type: str
    collection_notes: str | None = None


@dataclass(frozen=True)
class LabReportResultRow:
    """Persisted individual diagnostic test finding included in a finalized report."""

    result_id: str
    test_name: str
    test_code: str | None
    result_value: str
    unit: str | None
    reference_range: str | None
    abnormal_indicator: str
    status: str


@dataclass(frozen=True)
class LabReportRenderInput:
    """Authoritative persisted data payload for rendering a laboratory PDF report."""

    report_id: str
    order_id: str
    laboratory_name: str
    laboratory_reg_number: str | None
    laboratory_address: str | None
    laboratory_phone: str | None
    laboratory_email: str | None
    hospital_name: str | None
    hospital_location: str | None
    patient_id: str
    patient_name: str
    patient_dob: str | None
    patient_gender: str | None
    patient_blood_group: str | None
    ordering_doctor_name: str | None
    ordering_doctor_specialty: str | None
    ordering_doctor_reg: str | None
    order_created_at: str
    clinical_indication: str | None
    specimen: SpecimenSummary
    results: list[LabReportResultRow] = field(default_factory=list)
    verified_by_name: str = "Laboratory Staff"
    verified_by_role: str = "LAB_ADMIN"
    verified_at: str = ""
    generated_at: str = ""
    data_sha256: str = ""


def _to_pdf_safe(text: str | None) -> str:
    """Normalize text for WinAnsi / Type1 PDF built-in fonts cleanly."""
    if not text:
        return ""
    replacements = {
        "\u2022": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00b0": " deg ",
        "\u00b5": "u",
        "\u03bc": "u",
        "\u2264": "<=",
        "\u2265": ">=",
        "\r\n": " ",
        "\n": " ",
        "\r": " ",
        "\t": " ",
    }
    out = str(text)
    for k, v in replacements.items():
        out = out.replace(k, v)
    # Strip any non-printable / outside basic latin-1 characters cleanly
    cleaned = "".join(ch if 32 <= ord(ch) <= 255 else "?" for ch in out)
    return re.sub(r"\s+", " ", cleaned).strip()


def _pdf_literal(text: str) -> str:
    """Escape text for PDF literal string parentheses."""
    safe = _to_pdf_safe(text)
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def evaluate_abnormal_indicator(result_value: str | None, reference_range: str | None) -> str:
    """Conservatively evaluate abnormal indicator ONLY when supported by DB range & value.

    Never invents reference ranges or diagnoses when data is missing or non-standard.
    """
    if not result_value or not str(result_value).strip():
        return "PENDING"
    if not reference_range or not str(reference_range).strip():
        return "N/A"

    val_raw = str(result_value).strip()
    ref_raw = str(reference_range).strip()
    val_lower = val_raw.lower()
    ref_lower = ref_raw.lower()

    # Qualitative rule matching when explicit normal negative markers exist
    negative_markers = ("negative", "non-reactive", "non reactive", "normal", "absent", "not detected")
    positive_markers = ("positive", "reactive", "detected", "present", "abnormal")
    if any(m in ref_lower for m in negative_markers):
        if any(p in val_lower for p in positive_markers) and not any(n in val_lower for n in ("non-reactive", "non reactive", "not detected")):
            return "ABNORMAL"
        if any(n in val_lower for n in negative_markers):
            return "NORMAL"

    # Extract leading numeric value from result
    num_match = re.search(r"[-+]?\d+(?:\.\d+)?", val_raw)
    if not num_match:
        return "SEE REF"
    try:
        numeric_val = float(num_match.group(0))
    except ValueError:
        return "SEE REF"

    # Interval: "70 - 99" or "12.0 to 16.0"
    range_match = re.search(
        r"([-+]?\d+(?:\.\d+)?)\s*(?:-|to)\s*([-+]?\d+(?:\.\d+)?)",
        ref_raw,
        flags=re.IGNORECASE,
    )
    if range_match:
        low = float(range_match.group(1))
        high = float(range_match.group(2))
        if low <= high:
            if numeric_val < low:
                return "LOW"
            if numeric_val > high:
                return "HIGH"
            return "NORMAL"

    # Upper bound: "< 5.7" or "<= 200"
    upper_match = re.match(r"^\s*(<=|<)\s*([-+]?\d+(?:\.\d+)?)", ref_raw)
    if upper_match:
        op = upper_match.group(1)
        bound = float(upper_match.group(2))
        if (op == "<" and numeric_val >= bound) or (op == "<=" and numeric_val > bound):
            return "HIGH"
        return "NORMAL"

    # Lower bound: "> 40" or ">= 60"
    lower_match = re.match(r"^\s*(>=|>)\s*([-+]?\d+(?:\.\d+)?)", ref_raw)
    if lower_match:
        op = lower_match.group(1)
        bound = float(lower_match.group(2))
        if (op == ">" and numeric_val <= bound) or (op == ">=" and numeric_val < bound):
            return "LOW"
        return "NORMAL"

    return "SEE REF"


def parse_specimen_from_order_notes(order_id: uuid.UUID, order_notes: str | None) -> SpecimenSummary:
    """Extract persisted specimen intake metadata from LabOrder.order_notes."""
    ref = f"SPEC-{str(order_id)[:8].upper()}"
    if not order_notes:
        return SpecimenSummary(
            recorded=False,
            specimen_reference="Unavailable (Pending collection)",
            specimen_type="Pending / Not recorded",
            collection_notes=None,
        )
    matches = _SPECIMEN_RE.findall(order_notes)
    if not matches:
        return SpecimenSummary(
            recorded=False,
            specimen_reference="Unavailable (Pending collection)",
            specimen_type="Pending / Not recorded",
            collection_notes=None,
        )
    spec_type, notes = matches[-1]
    return SpecimenSummary(
        recorded=True,
        specimen_reference=ref,
        specimen_type=spec_type.strip() or "Recorded Specimen",
        collection_notes=notes.strip() if notes and notes.strip() else None,
    )


def parse_appointment_id_from_order_notes(order_notes: str | None) -> uuid.UUID | None:
    """Extract optional linked clinical encounter/appointment UUID if tagged."""
    if not order_notes:
        return None
    m = _APPOINTMENT_RE.search(order_notes)
    if not m:
        return None
    try:
        return uuid.UUID(m.group(1))
    except ValueError:
        return None


def strip_internal_tags(notes: str | None) -> str | None:
    """Remove internal machine tags while preserving human-authored clinical instructions."""
    if not notes:
        return None
    cleaned = _SPECIMEN_RE.sub("", notes)
    cleaned = _APPOINTMENT_RE.sub("", cleaned)
    for pat in _TAG_PATTERNS.values():
        cleaned = pat.sub("", cleaned)
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    joined = " | ".join(lines).strip()
    return joined or None


def compute_canonical_data_sha256(
    *,
    order_id: uuid.UUID | str,
    patient_id: uuid.UUID | str,
    doctor_id: uuid.UUID | str | None,
    laboratory_id: uuid.UUID | str | None,
    reviewed_by: uuid.UUID | str | None,
    reviewed_at_iso: str,
    results: list[dict],
) -> str:
    """Compute deterministic SHA-256 hex digest of verified laboratory order & results state."""
    sorted_results = sorted(
        [
            {
                "id": str(r["id"]),
                "lab_test_id": str(r["lab_test_id"]),
                "test_name": str(r.get("test_name") or ""),
                "result_value": str(r.get("result_value") or ""),
                "unit": str(r.get("unit") or ""),
                "reference_range": str(r.get("reference_range") or ""),
                "status": str(r.get("status") or ""),
            }
            for r in results
        ],
        key=lambda x: x["id"],
    )
    canonical_payload = {
        "order_id": str(order_id),
        "patient_id": str(patient_id),
        "doctor_id": str(doctor_id) if doctor_id else None,
        "laboratory_id": str(laboratory_id) if laboratory_id else None,
        "reviewed_by": str(reviewed_by) if reviewed_by else None,
        "reviewed_at": reviewed_at_iso,
        "results": sorted_results,
    }
    encoded = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _hmac_signing_key() -> bytes:
    """Derive server-side HMAC-SHA256 signing key from configured secret."""
    settings = get_settings()
    secret = settings.effective_jwt_secret
    return hashlib.sha256(f"{secret}:medinexus-lab-report-seal-v1".encode("utf-8")).digest()


def compute_report_hmac_seal(
    *,
    report_id: uuid.UUID | str,
    order_id: uuid.UUID | str,
    data_sha256: str,
    pdf_sha256: str,
    reviewed_by: uuid.UUID | str | None,
    reviewed_at_iso: str,
) -> str:
    """Compute keyed HMAC-SHA256 seal binding report ID, verified data, verifier, and PDF bytes."""
    message = "|".join(
        [
            str(report_id),
            str(order_id),
            data_sha256,
            pdf_sha256,
            str(reviewed_by) if reviewed_by else "NONE",
            reviewed_at_iso,
        ]
    ).encode("utf-8")
    return hmac.new(_hmac_signing_key(), message, hashlib.sha256).hexdigest()


def verify_report_hmac_seal(
    *,
    provided_seal: str,
    report_id: uuid.UUID | str,
    order_id: uuid.UUID | str,
    data_sha256: str,
    pdf_sha256: str,
    reviewed_by: uuid.UUID | str | None,
    reviewed_at_iso: str,
) -> bool:
    """Constant-time verification of HMAC-SHA256 report seal."""
    if not provided_seal:
        return False
    expected = compute_report_hmac_seal(
        report_id=report_id,
        order_id=order_id,
        data_sha256=data_sha256,
        pdf_sha256=pdf_sha256,
        reviewed_by=reviewed_by,
        reviewed_at_iso=reviewed_at_iso,
    )
    return hmac.compare_digest(expected.lower(), provided_seal.strip().lower())


def parse_report_integrity_tags(report_text: str | None) -> dict[str, str | None]:
    """Extract persisted integrity verification tags from MedicalReport.report_text."""
    parsed: dict[str, str | None] = {k: None for k in _TAG_PATTERNS}
    if not report_text:
        return parsed
    for key, pattern in _TAG_PATTERNS.items():
        match = pattern.search(report_text)
        if match:
            parsed[key] = match.group(1)
    return parsed


# ---------------------------------------------------------------------------
# Pure-Python PDF 1.4 Medical Report Writer
# ---------------------------------------------------------------------------


class _PdfDocumentBuilder:
    """Minimal, crisp A4 PDF 1.4 vector + text generator using standard Type1 Helvetica/Courier fonts."""

    PAGE_WIDTH = 595.0
    PAGE_HEIGHT = 842.0
    MARGIN_LEFT = 40.0
    MARGIN_RIGHT = 40.0
    CONTENT_WIDTH = 515.0  # 595 - 80
    FOOTER_Y = 48.0
    MIN_BODY_Y = 72.0

    def __init__(self, report_id: str) -> None:
        self.report_id = report_id
        self.pages: list[list[str]] = []
        self.y = 0.0
        self._start_new_page(is_continuation=False)

    def _start_new_page(self, is_continuation: bool = True) -> None:
        self.pages.append([])
        self.y = self.PAGE_HEIGHT - 44.0
        if is_continuation:
            self.draw_filled_rect(self.MARGIN_LEFT, self.y - 20.0, self.CONTENT_WIDTH, 22.0, (0.94, 0.96, 0.99))
            self.draw_text(
                self.MARGIN_LEFT + 8.0,
                self.y - 13.0,
                f"MediNexus AI Laboratory Diagnostic Report (Continued)  |  Report ID: {self.report_id}",
                font="/F2",
                size=8.5,
                rgb=(0.06, 0.14, 0.28),
            )
            self.y -= 32.0

    def ensure_space(self, needed_height: float) -> None:
        if self.y - needed_height < self.MIN_BODY_Y:
            self._start_new_page(is_continuation=True)

    def _cur(self) -> list[str]:
        return self.pages[-1]

    def draw_filled_rect(
        self, x: float, y: float, w: float, h: float, rgb: tuple[float, float, float]
    ) -> None:
        r, g, b = rgb
        self._cur().append(f"q {r:.3f} {g:.3f} {b:.3f} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f Q")

    def draw_stroke_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        rgb: tuple[float, float, float] = (0.80, 0.84, 0.88),
        line_width: float = 0.6,
    ) -> None:
        r, g, b = rgb
        self._cur().append(
            f"q {line_width:.2f} w {r:.3f} {g:.3f} {b:.3f} RG {x:.2f} {y:.2f} {w:.2f} {h:.2f} re S Q"
        )

    def draw_line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        rgb: tuple[float, float, float] = (0.80, 0.84, 0.88),
        line_width: float = 0.6,
    ) -> None:
        r, g, b = rgb
        self._cur().append(
            f"q {line_width:.2f} w {r:.3f} {g:.3f} {b:.3f} RG {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q"
        )

    def draw_text(
        self,
        x: float,
        y: float,
        text: str,
        font: str = "/F1",
        size: float = 9.0,
        rgb: tuple[float, float, float] = (0.10, 0.14, 0.22),
    ) -> None:
        r, g, b = rgb
        lit = _pdf_literal(text)
        self._cur().append(
            f"BT {font} {size:.1f} Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {x:.2f} {y:.2f} Tm ({lit}) Tj ET"
        )

    @staticmethod
    def wrap_text(text: str | None, max_width_pts: float, font_size: float = 8.5, mono: bool = False) -> list[str]:
        clean = _to_pdf_safe(text)
        if not clean:
            return []
        avg_char_w = font_size * (0.60 if mono else 0.50)
        max_chars = max(8, int(max_width_pts / avg_char_w))
        words = clean.split(" ")
        lines: list[str] = []
        current = ""
        for word in words:
            if len(word) > max_chars:
                if current:
                    lines.append(current)
                    current = ""
                for idx in range(0, len(word), max_chars):
                    lines.append(word[idx : idx + max_chars])
                continue
            candidate = f"{current} {word}".strip() if current else word
            if len(candidate) <= max_chars:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or [""]

    def finalize_pdf_bytes(self) -> bytes:
        total_pages = len(self.pages)
        for idx, page_cmds in enumerate(self.pages, start=1):
            # Render clean footer line & page numbering on each page
            page_cmds.append(
                f"q 0.6 w 0.80 0.84 0.88 RG {self.MARGIN_LEFT:.2f} {self.FOOTER_Y:.2f} m "
                f"{self.MARGIN_LEFT + self.CONTENT_WIDTH:.2f} {self.FOOTER_Y:.2f} l S Q"
            )
            left_lit = _pdf_literal(f"MediNexus AI Laboratory Reporting  |  Report ID: {self.report_id}")
            right_lit = _pdf_literal(f"Page {idx} of {total_pages}")
            page_cmds.append(
                f"BT /F1 7.5 Tf 0.39 0.45 0.54 rg 1 0 0 1 {self.MARGIN_LEFT:.2f} {self.FOOTER_Y - 12.0:.2f} Tm ({left_lit}) Tj ET"
            )
            page_cmds.append(
                f"BT /F2 7.5 Tf 0.20 0.25 0.33 rg 1 0 0 1 {self.PAGE_WIDTH - self.MARGIN_RIGHT - 55.0:.2f} {self.FOOTER_Y - 12.0:.2f} Tm ({right_lit}) Tj ET"
            )

        objects: list[bytes] = []

        def add_obj(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        # 1: Catalog, 2: Pages placeholder
        catalog_id = add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
        pages_id = add_obj(b"")  # filled after pages are added

        f1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        f3_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")
        f4_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>")

        page_obj_ids: list[int] = []
        for page_cmds in self.pages:
            stream_data = "\n".join(page_cmds).encode("latin-1", errors="replace")
            compressed = zlib.compress(stream_data)
            content_id = add_obj(
                f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
                + compressed
                + b"\nendstream"
            )
            page_id = add_obj(
                (
                    f"<< /Type /Page /Parent {pages_id} 0 R "
                    f"/MediaBox [0 0 {int(self.PAGE_WIDTH)} {int(self.PAGE_HEIGHT)}] "
                    f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R /F3 {f3_id} 0 R /F4 {f4_id} 0 R >> >> "
                    f"/Contents {content_id} 0 R >>"
                ).encode("ascii")
            )
            page_obj_ids.append(page_id)

        kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
        objects[pages_id - 1] = f"<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_obj_ids)} >>".encode("ascii")

        # Assemble PDF byte stream with valid xref offsets
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for obj_num, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{obj_num} 0 obj\n".encode("ascii"))
            out.extend(body)
            out.extend(b"\nendobj\n")

        xref_offset = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)


def render_laboratory_report_pdf(data: LabReportRenderInput) -> bytes:
    """Render a professional multi-page clinical diagnostic laboratory PDF report."""
    pdf = _PdfDocumentBuilder(report_id=data.report_id)
    left = pdf.MARGIN_LEFT
    width = pdf.CONTENT_WIDTH

    # 1. Top Navy Banner Header
    banner_h = 68.0
    banner_y = pdf.y - banner_h
    pdf.draw_filled_rect(left, banner_y, width, banner_h, (0.06, 0.14, 0.29))
    pdf.draw_text(left + 14.0, pdf.y - 22.0, "MEDINEXUS AI DIAGNOSTIC LABORATORY REPORT", font="/F2", size=12.5, rgb=(1.0, 1.0, 1.0))
    pdf.draw_text(left + 14.0, pdf.y - 38.0, f"Issuing Facility: {data.laboratory_name}", font="/F2", size=9.5, rgb=(0.75, 0.87, 1.0))
    lab_meta_parts = []
    if data.laboratory_reg_number:
        lab_meta_parts.append(f"Accredit/Reg: {data.laboratory_reg_number}")
    if data.laboratory_phone:
        lab_meta_parts.append(f"Tel: {data.laboratory_phone}")
    if data.laboratory_email:
        lab_meta_parts.append(data.laboratory_email)
    lab_meta_line = "  |  ".join(lab_meta_parts) if lab_meta_parts else "Licensed Diagnostic Laboratory Facility"
    pdf.draw_text(left + 14.0, pdf.y - 52.0, lab_meta_line, font="/F1", size=8.0, rgb=(0.82, 0.88, 0.96))

    # Verified Status Badge on right side of banner
    pdf.draw_filled_rect(left + width - 115.0, pdf.y - 29.0, 102.0, 18.0, (0.06, 0.48, 0.34))
    pdf.draw_text(left + width - 103.0, pdf.y - 23.0, "VERIFIED FINAL", font="/F2", size=8.0, rgb=(1.0, 1.0, 1.0))
    pdf.y = banner_y - 14.0

    # 2. Report & Hospital Context Strip
    box_h = 46.0
    pdf.draw_filled_rect(left, pdf.y - box_h, width, box_h, (0.97, 0.98, 0.99))
    pdf.draw_stroke_rect(left, pdf.y - box_h, width, box_h)
    pdf.draw_text(left + 10.0, pdf.y - 15.0, "Report ID:", font="/F2", size=8.0)
    pdf.draw_text(left + 62.0, pdf.y - 15.0, data.report_id, font="/F3", size=8.0)
    pdf.draw_text(left + 280.0, pdf.y - 15.0, "Order ID:", font="/F2", size=8.0)
    pdf.draw_text(left + 328.0, pdf.y - 15.0, data.order_id, font="/F3", size=8.0)

    hosp_display = data.hospital_name or "Independent / Not linked to hospital"
    if data.hospital_location:
        hosp_display = f"{hosp_display} ({data.hospital_location})"
    pdf.draw_text(left + 10.0, pdf.y - 29.0, "Hospital:", font="/F2", size=8.0)
    pdf.draw_text(left + 62.0, pdf.y - 29.0, hosp_display[:44], font="/F1", size=8.0)
    pdf.draw_text(left + 280.0, pdf.y - 29.0, "Ordered:", font="/F2", size=8.0)
    pdf.draw_text(left + 328.0, pdf.y - 29.0, data.order_created_at, font="/F1", size=8.0)

    if data.laboratory_address:
        pdf.draw_text(left + 10.0, pdf.y - 41.0, "Lab Address:", font="/F2", size=7.5, rgb=(0.35, 0.41, 0.50))
        pdf.draw_text(left + 68.0, pdf.y - 41.0, data.laboratory_address[:90], font="/F1", size=7.5, rgb=(0.35, 0.41, 0.50))
    pdf.y -= box_h + 12.0

    # 3. Two-Column Patient Identity & Specimen / Physician Block
    col_w = (width - 10.0) / 2.0
    block_h = 84.0
    pdf.ensure_space(block_h + 10.0)
    top_y = pdf.y

    # Left card: Patient Identity (minimum necessary PHI)
    pdf.draw_stroke_rect(left, top_y - block_h, col_w, block_h)
    pdf.draw_filled_rect(left, top_y - 18.0, col_w, 18.0, (0.93, 0.95, 0.98))
    pdf.draw_text(left + 8.0, top_y - 12.5, "PATIENT IDENTITY", font="/F2", size=8.0, rgb=(0.08, 0.18, 0.35))
    pdf.draw_text(left + 8.0, top_y - 31.0, f"Name: {data.patient_name}", font="/F2", size=8.5)
    pdf.draw_text(left + 8.0, top_y - 44.0, f"Patient Ref: {data.patient_id}", font="/F3", size=7.5)
    pdf.draw_text(
        left + 8.0,
        top_y - 57.0,
        f"DOB: {data.patient_dob or 'Not recorded'}   |   Gender: {data.patient_gender or 'Not recorded'}",
        font="/F1",
        size=8.0,
    )
    pdf.draw_text(
        left + 8.0,
        top_y - 70.0,
        f"Blood Group: {data.patient_blood_group or 'Not recorded'}",
        font="/F1",
        size=8.0,
    )

    # Right card: Ordering Clinician & Specimen Info
    right_x = left + col_w + 10.0
    pdf.draw_stroke_rect(right_x, top_y - block_h, col_w, block_h)
    pdf.draw_filled_rect(right_x, top_y - 18.0, col_w, 18.0, (0.93, 0.95, 0.98))
    pdf.draw_text(right_x + 8.0, top_y - 12.5, "ORDER & SPECIMEN DETAILS", font="/F2", size=8.0, rgb=(0.08, 0.18, 0.35))
    doc_label = (
        f"Dr. {data.ordering_doctor_name}"
        + (f" ({data.ordering_doctor_specialty})" if data.ordering_doctor_specialty else "")
        if data.ordering_doctor_name
        else "Self-ordered / Not assigned"
    )
    pdf.draw_text(right_x + 8.0, top_y - 31.0, f"Clinician: {doc_label[:42]}", font="/F1", size=8.0)
    pdf.draw_text(right_x + 8.0, top_y - 44.0, f"Specimen ID: {data.specimen.specimen_reference}", font="/F3", size=7.5)
    pdf.draw_text(right_x + 8.0, top_y - 57.0, f"Specimen Type: {data.specimen.specimen_type[:34]}", font="/F2", size=8.0)
    spec_notes = data.specimen.collection_notes or ("Recorded at laboratory intake" if data.specimen.recorded else "No specimen log recorded")
    pdf.draw_text(right_x + 8.0, top_y - 70.0, f"Intake Notes: {spec_notes[:36]}", font="/F1", size=7.8)

    pdf.y = top_y - block_h - 12.0

    # Optional clinical indication line
    if data.clinical_indication:
        ind_lines = pdf.wrap_text(f"Clinical Indication: {data.clinical_indication}", width - 16.0, 8.0)
        ind_h = 10.0 + len(ind_lines) * 11.0
        pdf.ensure_space(ind_h + 8.0)
        pdf.draw_filled_rect(left, pdf.y - ind_h, width, ind_h, (0.98, 0.99, 1.0))
        pdf.draw_stroke_rect(left, pdf.y - ind_h, width, ind_h)
        ty = pdf.y - 13.0
        for ln in ind_lines:
            pdf.draw_text(left + 8.0, ty, ln, font="/F1", size=8.0)
            ty -= 11.0
        pdf.y -= ind_h + 12.0

    # 4. Analytical Test Results Table
    pdf.ensure_space(48.0)
    pdf.draw_text(left, pdf.y - 10.0, "ANALYTICAL TEST RESULTS", font="/F2", size=9.5, rgb=(0.06, 0.14, 0.29))
    pdf.y -= 18.0

    # Column definitions: (label, width) summing to 515
    cols = [
        ("TEST NAME", 155.0),
        ("RESULT", 95.0),
        ("UNIT", 55.0),
        ("REFERENCE RANGE", 105.0),
        ("FLAG", 55.0),
        ("STATUS", 50.0),
    ]

    def draw_table_header() -> None:
        hdr_h = 20.0
        pdf.draw_filled_rect(left, pdf.y - hdr_h, width, hdr_h, (0.11, 0.22, 0.38))
        cx = left + 5.0
        for title, cw in cols:
            pdf.draw_text(cx, pdf.y - 13.5, title, font="/F2", size=7.5, rgb=(1.0, 1.0, 1.0))
            cx += cw
        pdf.y -= hdr_h

    draw_table_header()

    if not data.results:
        pdf.draw_stroke_rect(left, pdf.y - 24.0, width, 24.0)
        pdf.draw_text(left + 8.0, pdf.y - 15.0, "No test results recorded on file.", font="/F1", size=8.5)
        pdf.y -= 30.0
    else:
        for idx, row in enumerate(data.results):
            test_label = f"{row.test_name}" + (f" [{row.test_code}]" if row.test_code else "")
            c1 = pdf.wrap_text(test_label, cols[0][1] - 10.0, 8.0)
            c2 = pdf.wrap_text(row.result_value, cols[1][1] - 10.0, 8.0)
            c3 = pdf.wrap_text(row.unit or "-", cols[2][1] - 8.0, 8.0)
            c4 = pdf.wrap_text(row.reference_range or "Not specified", cols[3][1] - 10.0, 8.0)
            c5 = [row.abnormal_indicator]
            c6 = [row.status.upper()]

            max_lines = max(len(c1), len(c2), len(c3), len(c4), 1)
            row_h = max(22.0, 10.0 + max_lines * 10.5)

            if pdf.y - row_h < pdf.MIN_BODY_Y:
                pdf._start_new_page(is_continuation=True)
                draw_table_header()

            row_bottom = pdf.y - row_h
            bg = (0.98, 0.99, 1.0) if idx % 2 == 1 else (1.0, 1.0, 1.0)
            pdf.draw_filled_rect(left, row_bottom, width, row_h, bg)
            pdf.draw_stroke_rect(left, row_bottom, width, row_h, rgb=(0.86, 0.89, 0.93), line_width=0.5)

            col_texts = [c1, c2, c3, c4, c5, c6]
            cx = left + 5.0
            for col_idx, (_, cw) in enumerate(cols):
                lines_for_col = col_texts[col_idx]
                ty = pdf.y - 13.0
                font = "/F2" if col_idx in (0, 1, 4) else "/F1"
                color = (0.10, 0.14, 0.22)
                if col_idx == 4:
                    flag_u = row.abnormal_indicator.upper()
                    if flag_u in ("HIGH", "LOW", "ABNORMAL"):
                        color = (0.72, 0.12, 0.18)
                    elif flag_u == "NORMAL":
                        color = (0.06, 0.45, 0.28)
                for line in lines_for_col:
                    pdf.draw_text(cx, ty, line, font=font, size=8.0, rgb=color)
                    ty -= 10.5
                cx += cw

            pdf.y = row_bottom

    pdf.y -= 14.0

    # 5. Verification, Sign-Off & Integrity Block
    verify_box_h = 104.0
    pdf.ensure_space(verify_box_h + 62.0)
    v_bottom = pdf.y - verify_box_h
    pdf.draw_filled_rect(left, v_bottom, width, verify_box_h, (0.95, 0.97, 0.96))
    pdf.draw_stroke_rect(left, v_bottom, width, verify_box_h, rgb=(0.68, 0.82, 0.75), line_width=0.8)

    pdf.draw_text(left + 10.0, pdf.y - 15.0, "VERIFICATION & REPORT INTEGRITY ATTESTATION", font="/F2", size=8.5, rgb=(0.05, 0.35, 0.24))
    pdf.draw_text(left + 10.0, pdf.y - 30.0, f"Verified By: {data.verified_by_name} ({data.verified_by_role})", font="/F2", size=8.2)
    pdf.draw_text(left + 275.0, pdf.y - 30.0, f"Verified Timestamp: {data.verified_at}", font="/F1", size=8.0)
    pdf.draw_text(left + 10.0, pdf.y - 44.0, f"Verification Scheme: {SIGNATURE_SCHEME_LABEL}", font="/F1", size=8.0)
    pdf.draw_text(left + 275.0, pdf.y - 44.0, f"Generated Timestamp: {data.generated_at}", font="/F1", size=8.0)
    pdf.draw_text(left + 10.0, pdf.y - 59.0, "Canonical Data SHA-256 Digest:", font="/F2", size=7.8)
    pdf.draw_text(left + 10.0, pdf.y - 71.0, data.data_sha256, font="/F3", size=7.5, rgb=(0.15, 0.22, 0.32))
    pdf.draw_text(
        left + 10.0,
        pdf.y - 86.0,
        "Tamper Detection Note: SHA-256 PDF checksum and keyed HMAC-SHA256 seal are stored server-side",
        font="/F1",
        size=7.4,
        rgb=(0.30, 0.38, 0.46),
    )
    pdf.draw_text(
        left + 10.0,
        pdf.y - 96.0,
        "to verify report authenticity. Certificate-based X.509/PKI legal digital signature is not configured.",
        font="/F1",
        size=7.4,
        rgb=(0.30, 0.38, 0.46),
    )

    pdf.y = v_bottom - 12.0

    # 6. Clinical Disclaimer Block
    disclaimer_text = (
        "CLINICAL REPORT DISCLAIMER: Analytical findings in this report reflect measurements performed by the "
        "issuing laboratory on submitted specimens. Reference ranges are displayed only when recorded in the "
        "laboratory record. Diagnostic interpretation and clinical management must be performed by a qualified "
        "treating physician correlating clinical history and examination."
    )
    disc_lines = pdf.wrap_text(disclaimer_text, width - 16.0, 7.3)
    disc_h = 10.0 + len(disc_lines) * 9.5
    pdf.ensure_space(disc_h + 10.0)
    pdf.draw_filled_rect(left, pdf.y - disc_h, width, disc_h, (0.98, 0.98, 0.99))
    pdf.draw_stroke_rect(left, pdf.y - disc_h, width, disc_h, rgb=(0.86, 0.89, 0.92), line_width=0.5)
    dy = pdf.y - 12.0
    for dl in disc_lines:
        pdf.draw_text(left + 8.0, dy, dl, font="/F1", size=7.3, rgb=(0.36, 0.42, 0.50))
        dy -= 9.5

    return pdf.finalize_pdf_bytes()
