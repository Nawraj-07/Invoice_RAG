"""Backfill documents.doc_type and Qdrant payload without re-embedding.

Safe: Postgres UPDATE + Qdrant set_payload only. No D:\\data writes.
Large documents are updated in point-id batches to avoid timeouts.
"""

from __future__ import annotations

import argparse
import time

from sqlalchemy import text

from app.core.config import settings
from app.db import SessionLocal, init_db
from app.ingest.doc_type import classify_doc_type
from app.ingest.qdrant_store import get_qdrant_client, list_points_for_document
from app.models.document import Document


def _set_payload_batched(client, document_id: int, dtype: str, batch: int = 256) -> None:
    points = list_points_for_document(client, document_id)
    ids = [int(p["id"]) for p in points if p.get("id") is not None]
    for i in range(0, len(ids), batch):
        chunk_ids = ids[i : i + batch]
        if not chunk_ids:
            continue
        client.set_payload(
            collection_name=settings.QDRANT_COLLECTION,
            payload={"doc_type": dtype},
            points=chunk_ids,
            wait=True,
        )
        time.sleep(0.05)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--skip-qdrant", action="store_true")
    args = parser.parse_args()

    init_db()
    session = SessionLocal()
    try:
        session.execute(
            text(
                "ALTER TABLE documents ADD COLUMN IF NOT EXISTS "
                "doc_type VARCHAR(32)"
            )
        )
        session.commit()
    finally:
        session.close()

    session = SessionLocal()
    client = None if args.skip_qdrant else get_qdrant_client()
    updated = 0
    try:
        q = session.query(Document).order_by(Document.id)
        if args.limit > 0:
            q = q.limit(args.limit)
        docs = q.all()
        for doc in docs:
            dtype = classify_doc_type(doc.relative_path)
            if doc.doc_type == dtype:
                continue
            print(f"{doc.id}\t{dtype}\t{doc.relative_path}")
            if args.dry_run:
                continue
            doc.doc_type = dtype
            session.commit()
            if client is not None and doc.ingest_status == "embedded":
                try:
                    _set_payload_batched(client, int(doc.id), dtype)
                except Exception as exc:
                    print(f"  qdrant_skip doc={doc.id}: {exc}")
            updated += 1
        print(f"updated={updated} dry_run={args.dry_run}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
