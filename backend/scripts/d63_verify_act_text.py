"""Deeper text probe for CGST Act PDF (encoding / OCR check)."""

from __future__ import annotations

from pathlib import Path

import fitz

p = Path(r"D:\workspace\INVOICE_RAG\statutory_sources\gst\CGST_Act_Updated_31082021.pdf")
doc = fitz.open(p)
print("pages", len(doc))
# Scan all pages for ITC / section 16 markers
hits = []
for i, page in enumerate(doc):
    t = page.get_text()
    low = t.lower()
    if (
        "input tax credit" in low
        or "eligibility and conditions" in low
        or "section 16" in low
        or "16." in t[:80]
    ):
        if "input tax" in low or "eligibility" in low or "credit" in low:
            hits.append((i + 1, t[:300].replace("\n", " | ")))
print("candidate pages", len(hits))
for h in hits[:8]:
    print("--- page", h[0])
    print(h[1][:280])

# Check if mostly empty text (scanned)
empty = sum(1 for page in doc if len(page.get_text().strip()) < 20)
print("near_empty_pages", empty, "/", len(doc))
# Sample page 40-50
for i in range(38, 48):
    t = doc[i].get_text()
    print(f"page {i+1} chars={len(t)} sample={t[:120]!r}")
