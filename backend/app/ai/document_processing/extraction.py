import re

from app.ai.document_processing.ocr import OCRPage

_CLASSIFICATION_TERMS = {
    "LAB_REPORT": ("laboratory", "lab report", "specimen", "reference range", "result"),
    "PRESCRIPTION": ("prescription", "medication", "dosage", "frequency", "take "),
    "DISCHARGE_SUMMARY": ("discharge summary", "discharge diagnosis", "discharge date"),
    "IMAGING_REPORT": ("radiology", "imaging report", "findings:", "impression:"),
}
_LAB_VALUE = re.compile(r"^[<>]?\s*-?\d+(?:[.,]\d+)?(?:\s*[%A-Za-zµμ/]+)?$")
_LAB_SPLIT = re.compile(r"\s*\|\s*|\t+|\s{2,}")
_LAB_LABEL = re.compile(r"^(?:test|analyte|investigation)\s*[:\-]\s*(.+)$", re.IGNORECASE)
_RESULT_LABEL = re.compile(r"^(?:result|value)\s*[:\-]\s*(.+)$", re.IGNORECASE)
_LAB_LABELS = {
    "hemoglobin": ("Hemoglobin", "g/dL"),
    "hb": ("Hemoglobin", "g/dL"),
    "glucose": ("Glucose", None),
    "fasting glucose": ("Glucose", None),
    "hba1c": ("HbA1c", "%"),
    "wbc": ("White blood cell count", None),
    "white blood cell count": ("White blood cell count", None),
    "platelets": ("Platelets", None),
    "creatinine": ("Creatinine", None),
    "sodium": ("Sodium", None),
    "potassium": ("Potassium", None),
}


def classify_document(pages: list[OCRPage]) -> str:
    text = "\n".join(page.text.casefold() for page in pages)
    scores = {
        kind: sum(text.count(term) for term in terms)
        for kind, terms in _CLASSIFICATION_TERMS.items()
    }
    highest = max(scores.values(), default=0)
    winners = [kind for kind, score in scores.items() if score == highest and score > 0]
    return winners[0] if len(winners) == 1 else "UNKNOWN"


def extract_clinical_entities(pages: list[OCRPage]) -> list[dict]:
    entities: list[dict] = []
    for page in pages:
        for line in page.text.splitlines():
            line = line.strip()
            if not line or len(line) > 1000:
                continue
            row = _extract_delimited_lab_row(line, page.page_number, page.confidence)
            if row:
                entities.extend(row)
                continue
            labeled = _extract_labeled_lab_values(line, page.page_number, page.confidence)
            if labeled:
                entities.extend(labeled)
                continue
            if re.match(
                r"^(?:dose|dosage|frequency|route|duration|medicine|medication)\s*[:\-]",
                line,
                re.IGNORECASE,
            ):
                entities.append(
                    _entity("RX_INSTRUCTION", line.split(":", 1)[-1].split("-", 1)[-1].strip(), line, page)
                )
    return entities[:500]


def _extract_delimited_lab_row(line: str, page_number: int, confidence: float | None) -> list[dict]:
    columns = [part.strip() for part in _LAB_SPLIT.split(line) if part.strip()]
    if len(columns) < 2 or len(columns[0]) > 100:
        return []
    value_column = next((index for index in range(1, len(columns)) if _LAB_VALUE.fullmatch(columns[index])), None)
    if value_column is None or len(columns[0]) < 2:
        return []
    unit = columns[value_column].split()[-1] if len(columns[value_column].split()) > 1 else None
    value = columns[value_column]
    if unit:
        value = " ".join(columns[value_column].split()[:-1])
    entities = [
        {
            "entity_type": "LAB_TEST",
            "value": columns[0],
            "unit": None,
            "source_page": page_number,
            "confidence": confidence,
            "source_excerpt": line,
        },
        {
            "entity_type": "LAB_RESULT",
            "value": value,
            "unit": unit or (columns[value_column + 1] if value_column + 1 < len(columns) else None),
            "source_page": page_number,
            "confidence": confidence,
            "source_excerpt": line,
        },
    ]
    for index, kind in ((value_column + 1, "LAB_UNIT"), (value_column + 2, "LAB_REFERENCE_RANGE")):
        if index < len(columns):
            entities.append(
                {
                    "entity_type": kind,
                    "value": columns[index],
                    "unit": None,
                    "source_page": page_number,
                    "confidence": confidence,
                    "source_excerpt": line,
                }
            )
    return entities


def _extract_labeled_lab_values(
    line: str, page_number: int, confidence: float | None
) -> list[dict]:
    test_match = _LAB_LABEL.fullmatch(line)
    value_match = _RESULT_LABEL.fullmatch(line)
    if test_match:
        test_name = test_match.group(1).strip()
        if test_name.casefold() not in _LAB_LABELS:
            return []
        display_name, unit = _LAB_LABELS[test_name.casefold()]
        return [
            {
                "entity_type": "LAB_TEST",
                "value": display_name,
                "unit": None,
                "source_page": page_number,
                "confidence": confidence,
                "source_excerpt": line,
            },
            {
                "entity_type": "LAB_TEST_UNIT",
                "value": unit,
                "unit": None,
                "source_page": page_number,
                "confidence": confidence,
                "source_excerpt": line,
            },
        ] if unit else [
            {
                "entity_type": "LAB_TEST",
                "value": display_name,
                "unit": None,
                "source_page": page_number,
                "confidence": confidence,
                "source_excerpt": line,
            }
        ]
    if value_match:
        value = value_match.group(1).strip()
        if _LAB_VALUE.fullmatch(value):
            return [
                {
                    "entity_type": "LAB_RESULT",
                    "value": value,
                    "unit": None,
                    "source_page": page_number,
                    "confidence": confidence,
                    "source_excerpt": line,
                }
            ]
    return []


def _entity(kind: str, value: str, line: str, page: OCRPage) -> dict:
    return {
        "entity_type": kind,
        "value": value[:500],
        "unit": None,
        "source_page": page.page_number,
        "confidence": page.confidence,
        "source_excerpt": line,
    }
