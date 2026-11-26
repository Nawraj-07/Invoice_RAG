"""Verify downloaded CGST PDF magic bytes and key provisions."""

from __future__ import annotations

from pathlib import Path

import fitz

ROOT = Path(r"D:\workspace\INVOICE_RAG\statutory_sources\gst")


def main() -> None:
    for p in sorted(ROOT.glob("CGST_*.pdf")):
        magic = p.read_bytes()[:5]
        print(p.name, magic, p.stat().st_size)
        doc = fitz.open(p)
        full = []
        for i, page in enumerate(doc):
            full.append(page.get_text())
            if i > 80:
                # enough to catch early chapters; Rules Rule 46 may be later
                pass
        text = "\n".join(full)
        print("  pages", len(doc))
        print("  Section 16", "Section 16" in text or "16. Eligibility" in text)
        print("  Section 17", "Section 17" in text or "17. Apportionment" in text)
        print("  Rule 36", "Rule 36" in text or "36. Documentary" in text)
        print("  Rule 37", "Rule 37" in text or "37. Reversal" in text)
        print("  Rule 46", "Rule 46" in text or "46. Tax invoice" in text)
        # search page for Rule 46
        for i, page in enumerate(doc):
            t = page.get_text()
            if "46. Tax invoice" in t or "Rule 46" in t and "tax invoice" in t.lower():
                print("  Rule 46 first page index", i + 1)
                print("  snippet:", t[:240].replace("\n", " "))
                break
        for i, page in enumerate(doc):
            t = page.get_text()
            if "16. Eligibility and conditions" in t or (
                "Section 16" in t and "input tax credit" in t.lower()
            ):
                print("  Section 16 first page index", i + 1)
                print("  snippet:", t[:240].replace("\n", " "))
                break


if __name__ == "__main__":
    main()
