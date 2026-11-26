"""Embed all documents with status 'chunked' (resume after API key fix).

Usage:
  set PYTHONPATH=backend
  python backend/scripts/embed_pending.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.ingest.embed_service import embed_document
from app.models.document import Document


def main() -> int:
    init_db()
    session = SessionLocal()
    ok = 0
    failed = 0
    try:
        docs = session.scalars(
            select(Document).where(Document.ingest_status == "chunked")
        ).all()
        print(f"Pending chunked documents: {len(docs)}")
        for doc in docs:
            try:
                result = embed_document(doc.id, session)
                print(
                    f"OK id={doc.id} chunks={result['chunk_count']} "
                    f"path={doc.relative_path}"
                )
                ok += 1
            except Exception as exc:  # noqa: BLE001
                print(f"FAIL id={doc.id} path={doc.relative_path}: {exc}")
                failed += 1
                session.rollback()
    finally:
        session.close()
    print(f"Done ok={ok} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
