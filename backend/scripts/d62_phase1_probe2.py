"""Extra read-only evidence probes for Rule 46 / Section 16 outside bank GN."""

from __future__ import annotations

import json

from sqlalchemy import text

from app.db import SessionLocal


def main() -> None:
    s = SessionLocal()
    out = {}
    out["rule46_any_outside_bank"] = [
        dict(r)
        for r in s.execute(
            text(
                """
                SELECT d.relative_path, d.doc_type, c.page_number,
                       left(c.text, 200) AS preview
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE d.ingest_status = 'embedded'
                  AND c.text ILIKE '%Rule 46%'
                  AND d.relative_path NOT ILIKE '%Audit of Banks%'
                ORDER BY d.relative_path, c.page_number
                LIMIT 15
                """
            )
        ).mappings().all()
    ]
    out["section16_any_outside_bank"] = [
        dict(r)
        for r in s.execute(
            text(
                """
                SELECT d.relative_path, d.doc_type, c.page_number,
                       left(c.text, 200) AS preview
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE d.ingest_status = 'embedded'
                  AND c.text ILIKE '%Section 16%'
                  AND d.relative_path NOT ILIKE '%Audit of Banks%'
                ORDER BY
                  CASE WHEN d.relative_path ILIKE '%Audit_Tax%' THEN 0 ELSE 1 END,
                  d.relative_path, c.page_number
                LIMIT 15
                """
            )
        ).mappings().all()
    ]
    out["input_tax_credit_outside_bank"] = [
        dict(r)
        for r in s.execute(
            text(
                """
                SELECT d.relative_path, d.doc_type, c.page_number,
                       left(c.text, 200) AS preview
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE d.ingest_status = 'embedded'
                  AND c.text ILIKE '%Input Tax Credit%'
                  AND d.relative_path NOT ILIKE '%Audit of Banks%'
                ORDER BY
                  CASE WHEN d.relative_path ILIKE '%Audit_Tax%' THEN 0
                       WHEN d.relative_path ILIKE '%GST%' THEN 1
                       ELSE 2 END,
                  c.page_number
                LIMIT 15
                """
            )
        ).mappings().all()
    ]
    out["doc_type_distribution"] = [
        dict(r)
        for r in s.execute(
            text(
                """
                SELECT coalesce(doc_type, 'null') AS doc_type, COUNT(*) AS n
                FROM documents WHERE ingest_status='embedded'
                GROUP BY 1 ORDER BY n DESC
                """
            )
        ).mappings().all()
    ]
    print(json.dumps(out, indent=2, default=str))
    s.close()


if __name__ == "__main__":
    main()
