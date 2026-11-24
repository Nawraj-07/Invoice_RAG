"""Prompt checklists for common professional topics (R2-8)."""

from __future__ import annotations

import re

_ITC_RE = re.compile(
    r"\b(itc|input\s+tax\s+credit|section\s*16)\b",
    re.I,
)
_INVOICE_RE = re.compile(
    r"\b(gst\s+invoice|tax\s+invoice|invoice\s+(mandatory|details|fields)|rule\s*46)\b",
    re.I,
)

_ITC_CHECKLIST = """
When explaining ITC conditions, cover these checklist items (mark needs CA verification):
Mandatory themes under CGST Act s.16 / Rule 36 (confirm current text):
- Possession of tax invoice / debit note (or prescribed document)
- Receipt of goods and/or services
- Tax charged has been actually paid to the Government
- Return has been furnished
- Payment to supplier within 180 days (where applicable) else ITC reversal themes
Separate "mandatory statutory conditions" from "good practice / commonly checked items".
"""

_INVOICE_CHECKLIST = """
When listing GST tax invoice fields, separate:
Mandatory (Rule 46 themes — confirm current rule text): name/GSTIN of supplier, invoice number/date, recipient details where required, description/HSN as applicable, taxable value, rate, tax amounts (CGST/SGST/IGST), place of supply where required, etc.
Commonly included but not always mandatory: terms & conditions, bank details, signature blocks, logos.
Do NOT treat a sample invoice's commercial terms as statutory mandatory fields.
"""


def checklist_prompt_addon(question: str, *, enabled: bool = True) -> str:
    if not enabled:
        return ""
    parts: list[str] = []
    if _ITC_RE.search(question or ""):
        parts.append(_ITC_CHECKLIST.strip())
    if _INVOICE_RE.search(question or ""):
        parts.append(_INVOICE_CHECKLIST.strip())
    return ("\n" + "\n".join(parts)) if parts else ""
