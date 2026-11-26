"""D6.3 targeted ingest of verified CGST Act + Rules PDFs.

Registers files already present under DATA_ROOT/statutory_gst/, then
parse → chunk → embed for those document IDs only.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.core.config import settings
from app.db import SessionLocal
from app.ingest.chunk_service import chunk_document
from app.ingest.doc_type import classify_doc_type
from app.ingest.embed_service import embed_document
from app.ingest.parse_service import parse_document
from app.models.document import Document

FILES = [
    {
        "relative_path": "statutory_gst/CGST_Act_Updated_31082021.pdf",
        "doc_type": "statute",
    },
    {
        "relative_path": "statutory_gst/CGST_Rules_Updated_18042018.pdf",
        "doc_type": "rules",
    },
]


def _hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    root = Path(settings.DATA_ROOT).resolve()
    session = SessionLocal()
    results = []
    try:
        for spec in FILES:
            rel = spec["relative_path"]
            abs_path = (root / rel).resolve()
            if not abs_path.is_file():
                raise FileNotFoundError(abs_path)
            if not abs_path.is_relative_to(root):
                raise ValueError(f"path escapes DATA_ROOT: {abs_path}")

            existing = (
                session.query(Document).filter(Document.relative_path == rel).one_or_none()
            )
            if existing is None:
                doc = Document(
                    relative_path=rel,
                    size_bytes=abs_path.stat().st_size,
                    extension=".pdf",
                    content_hash=_hash(abs_path),
                    hash_skipped_reason=None,
                    ingest_status="discovered",
                    doc_type=spec["doc_type"],
                )
                session.add(doc)
                session.commit()
                session.refresh(doc)
            else:
                doc = existing
                # Ensure classification for re-runs
                if doc.doc_type != spec["doc_type"]:
                    doc.doc_type = spec["doc_type"]
                    session.commit()

            # Allow re-parse from discovered/parsed/failed; for re-embed path reset
            # carefully if already embedded: skip if already embedded with same hash.
            out = {
                "document_id": doc.id,
                "relative_path": rel,
                "doc_type": doc.doc_type,
                "prior_status": doc.ingest_status,
            }
            if doc.ingest_status == "embedded":
                out["action"] = "already_embedded"
                results.append(out)
                continue

            # Reset to discovered for clean pipeline if stuck mid-way
            if doc.ingest_status not in {"discovered", "parsed", "parse_failed"}:
                # chunked etc.
                doc.ingest_status = "discovered"
                session.commit()

            out["parse"] = parse_document(doc.id, session)
            out["chunk"] = chunk_document(doc.id, session)
            out["embed"] = embed_document(doc.id, session)
            session.refresh(doc)
            out["final_status"] = doc.ingest_status
            out["classified_heuristic"] = classify_doc_type(rel)
            results.append(out)

        print(json.dumps({"ok": True, "results": results}, indent=2, default=str))
    except Exception as exc:
        session.rollback()
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
