"""
Deterministic PDF 1.4 clinical document renderer for MediNexus AI.
Generates standards-compliant, multi-page PDF artifacts for finalized
laboratory reports and digital prescriptions without external OS dependencies.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass


def _pdf_escape(text: str) -> str:
    """Sanitize and escape text for PDF WinAnsi / ASCII string literals."""
    ascii_text = (
        text.replace("—", "-")
        .replace("–", "-")
        .replace("•", "*")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )
    return (
        ascii_text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


@dataclass(frozen=True)
class _PdfLine:
    text: str
    bold: bool = False
    size: int = 10
    indent: int = 0
    gap_after: int = 4


def _build_pdf_document(title: str, lines: list[_PdfLine]) -> bytes:
    """Renders structured clinical lines into a valid multi-page PDF 1.4 binary."""
    page_width = 595
    page_height = 842
    margin_x = 46
    top_y = 790
    bottom_y = 54

    pages_ops: list[list[str]] = [[]]
    y = top_y

    def _new_page() -> None:
        nonlocal y
        pages_ops.append([])
        y = top_y

    for line in lines:
        wrap_width = max(40, int((page_width - 2 * margin_x - line.indent) / (line.size * 0.54)))
        wrapped = textwrap.wrap(line.text, width=wrap_width) if line.text else [""]
        line_height = line.size + 4

        for idx, segment in enumerate(wrapped):
            if y - line_height < bottom_y:
                _new_page()
            font_ref = "/F2" if line.bold else "/F1"
            x = margin_x + line.indent
            pages_ops[-1].append(
                f"BT {font_ref} {line.size} Tf {x} {y} Td ({_pdf_escape(segment)}) Tj ET"
            )
            y -= line_height
        y -= line.gap_after

    # Build PDF objects cleanly:
    # 1: Catalog, 2: Pages, 3: Font Helvetica, 4: Font Helvetica-Bold,
    # then per page: (Page obj, Content stream obj)
    objects: list[bytes] = []

    font_regular_id = 3
    font_bold_id = 4

    page_ids: list[int] = []
    next_id = 5
    page_stream_pairs: list[tuple[int, int, bytes]] = []
    for ops in pages_ops:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_ids.append(page_id)
        stream_data = "\n".join(ops).encode("latin-1", "replace")
        page_stream_pairs.append((page_id, content_id, stream_data))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)

    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_ids)} >>\nendobj\n".encode("ascii")
    )
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )
    objects.append(
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n"
    )

    for page_id, content_id, stream_data in page_stream_pairs:
        page_obj = (
            f"{page_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width} {page_height}] "
            f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>\n"
            f"endobj\n"
        ).encode("ascii")
        content_obj = (
            f"{content_id} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    buf = bytearray(header)
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_pos = len(buf)
    total_objs = len(objects) + 1
    buf.extend(f"xref\n0 {total_objs}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    buf.extend(
        (
            f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buf)


def render_lab_report_pdf(
    *,
    report_id: str,
    order_id: str,
    laboratory_name: str,
    patient_name: str,
    patient_id: str,
    ordering_doctor: str | None,
    verified_by: str,
    verified_at_iso: str,
    order_notes: str | None,
    results: list[dict],
    data_sha256: str,
) -> bytes:
    """Renders a verified laboratory diagnostic report PDF artifact."""
    lines: list[_PdfLine] = [
        _PdfLine("MEDINEXUS AI — VERIFIED DIAGNOSTIC LABORATORY REPORT", bold=True, size=14, gap_after=6),
        _PdfLine("=" * 78, size=9, gap_after=6),
        _PdfLine(f"Report Reference : {report_id}", bold=True, size=10),
        _PdfLine(f"Lab Order ID     : {order_id}", size=10),
        _PdfLine(f"Laboratory       : {laboratory_name}", size=10),
        _PdfLine(f"Patient          : {patient_name} (ID: {patient_id})", size=10),
        _PdfLine(f"Ordering Doctor  : {ordering_doctor or 'Not specified'}", size=10),
        _PdfLine(f"Verified By      : {verified_by}", size=10),
        _PdfLine(f"Verified At (UTC): {verified_at_iso}", size=10, gap_after=8),
    ]
    if order_notes:
        lines.append(_PdfLine(f"Clinical Notes   : {order_notes}", size=10, gap_after=8))

    lines.append(_PdfLine("DIAGNOSTIC FINDINGS", bold=True, size=11, gap_after=4))
    lines.append(_PdfLine("-" * 78, size=9, gap_after=4))

    for idx, item in enumerate(results, start=1):
        test_name = item.get("testName") or "Laboratory Test"
        val = item.get("resultValue") or "N/A"
        unit = f" {item['unit']}" if item.get("unit") else ""
        ref = f" | Ref Range: {item['referenceRange']}" if item.get("referenceRange") else ""
        st = (item.get("status") or "verified").upper()
        lines.append(_PdfLine(f"{idx}. {test_name}", bold=True, size=10, gap_after=2))
        lines.append(_PdfLine(f"Result: {val}{unit}{ref} | Status: {st}", size=10, indent=16, gap_after=4))

    lines.extend(
        [
            _PdfLine("-" * 78, size=9, gap_after=6),
            _PdfLine("CRYPTOGRAPHIC INTEGRITY & PROVENANCE", bold=True, size=10, gap_after=2),
            _PdfLine(f"Canonical Clinical Data SHA-256: {data_sha256}", size=8, gap_after=2),
            _PdfLine(
                "Notice: Protected via server-side SHA-256 digest and HMAC-SHA256 integrity seal. "
                "This document does not carry an external X.509/PKI legal digital signature.",
                size=8,
                gap_after=2,
            ),
        ]
    )
    return _build_pdf_document(f"Lab Report {order_id}", lines)


def render_prescription_pdf(
    *,
    report_id: str,
    prescription_id: str,
    patient_name: str,
    patient_id: str,
    doctor_name: str,
    issued_at_iso: str,
    expires_at_iso: str | None,
    status: str,
    notes: str | None,
    items: list[dict],
    data_sha256: str,
) -> bytes:
    """Renders a digital prescription PDF artifact."""
    lines: list[_PdfLine] = [
        _PdfLine("MEDINEXUS AI — DIGITAL PRESCRIPTION RECORD", bold=True, size=14, gap_after=6),
        _PdfLine("=" * 78, size=9, gap_after=6),
        _PdfLine(f"Document Reference: {report_id}", bold=True, size=10),
        _PdfLine(f"Prescription ID   : {prescription_id}", size=10),
        _PdfLine(f"Patient           : {patient_name} (ID: {patient_id})", size=10),
        _PdfLine(f"Prescribing Doctor: Dr. {doctor_name}", size=10),
        _PdfLine(f"Issued At (UTC)   : {issued_at_iso}", size=10),
        _PdfLine(f"Expires At (UTC)  : {expires_at_iso or 'Standard clinical validity'}", size=10),
        _PdfLine(f"Status            : {status.upper()}", size=10, gap_after=8),
    ]
    if notes:
        lines.append(_PdfLine(f"Clinical Notes    : {notes}", size=10, gap_after=8))

    lines.append(_PdfLine("PRESCRIBED MEDICATIONS", bold=True, size=11, gap_after=4))
    lines.append(_PdfLine("-" * 78, size=9, gap_after=4))

    for idx, item in enumerate(items, start=1):
        med = item.get("medicineName") or "Medication"
        dosage = item.get("dosage") or "Standard"
        freq = item.get("frequency") or "As directed"
        dur = item.get("duration") or "N/A"
        route = item.get("route") or "Oral"
        instr = item.get("instructions") or ""
        lines.append(_PdfLine(f"{idx}. {med} ({dosage})", bold=True, size=10, gap_after=2))
        lines.append(_PdfLine(f"Schedule: {freq} | Duration: {dur} | Route: {route}", size=10, indent=16, gap_after=2))
        if instr:
            lines.append(_PdfLine(f"Instructions: {instr}", size=9, indent=16, gap_after=4))

    lines.extend(
        [
            _PdfLine("-" * 78, size=9, gap_after=6),
            _PdfLine("CRYPTOGRAPHIC INTEGRITY & PROVENANCE", bold=True, size=10, gap_after=2),
            _PdfLine(f"Canonical Prescription Data SHA-256: {data_sha256}", size=8, gap_after=2),
            _PdfLine(
                "Notice: Protected via server-side SHA-256 digest and HMAC-SHA256 integrity seal. "
                "This document does not carry an external X.509/PKI legal digital signature.",
                size=8,
                gap_after=2,
            ),
        ]
    )
    return _build_pdf_document(f"Prescription {prescription_id}", lines)
