"""Lightweight document classification heuristics."""

from __future__ import annotations

import re
from pathlib import Path

_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("invoice", re.compile(r"\binvoice\b|\btax\s*invoice\b|\bgstin\b", re.I)),
    ("financial_statement", re.compile(r"\bbalance\s*sheet\b|\bprofit\s*and\s*loss\b|\bP&L\b", re.I)),
    ("bank_statement", re.compile(r"\bbank\s*statement\b|\bopening\s*balance\b|\bclosing\s*balance\b", re.I)),
    ("contract", re.compile(r"\bagreement\b|\bhereinafter\b|\bparty\s+of\s+the\s+first\s+part\b", re.I)),
    ("tax_return", re.compile(r"\bITR\b|\bincome\s*tax\s*return\b|\bForm\s*16\b", re.I)),
    ("audit_report", re.compile(r"\bauditor'?s?\s*report\b|\bindependent\s*auditor\b", re.I)),
]


def classify_document(*, filename: str, sample_text: str) -> str:
    blob = f"{filename}\n{sample_text[:8000]}"
    for label, pattern in _RULES:
        if pattern.search(blob):
            return label
    ext = Path(filename).suffix.lower()
    if ext in {".xlsx", ".csv"}:
        return "spreadsheet"
    if ext in {".jpg", ".jpeg", ".png", ".tiff", ".tif"}:
        return "image_scan"
    if ext == ".pdf":
        return "pdf_document"
    return "other"
