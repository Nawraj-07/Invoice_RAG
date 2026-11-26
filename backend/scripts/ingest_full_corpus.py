"""Ingest all eligible PDFs under DATA_ROOT into Postgres + Qdrant.

- Read-only on DATA_ROOT (no moves/unzips)
- Skips ZIP/denied/skip dirs
- Includes over_size PDFs (streamed parse)
- Dedupes by content_hash when present
- Continues on per-document errors

Usage:
  set PYTHONPATH=backend
  python backend/scripts/ingest_full_corpus.py
  python backend/scripts/ingest_full_corpus.py --embed-only
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text

from app.core.config import settings
from app.db import SessionLocal, init_db
from app.ingest.discover import discover_files
from app.ingest.registry import register_file
from app.ingest.parse_service import parse_document
from app.ingest.chunk_service import chunk_document
from app.ingest.embed_service import embed_document
from app.models.document import Document
from qdrant_client import QdrantClient

_LOCK_PATH = Path(__file__).resolve().parents[2] / ".ingest_full_corpus.lock"
_lock_fh = None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        # Windows: OpenProcess succeeds only if the PID exists.
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    except Exception:  # noqa: BLE001
        return False


def acquire_run_lock() -> None:
    """Prevent concurrent ingest_full_corpus runs (race → UniqueViolation)."""
    global _lock_fh
    if _LOCK_PATH.exists():
        try:
            old_pid = int(_LOCK_PATH.read_text(encoding="utf-8").strip())
        except ValueError:
            old_pid = 0
        if _pid_alive(old_pid):
            print(
                f"ABORT: ingest_full_corpus already running (pid={old_pid}). "
                "Stop it before starting another.",
                flush=True,
            )
            raise SystemExit(2)
        _LOCK_PATH.unlink(missing_ok=True)

    _lock_fh = open(_LOCK_PATH, "w", encoding="utf-8")
    _lock_fh.write(str(os.getpid()))
    _lock_fh.flush()
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(_lock_fh.fileno(), msvcrt.LK_NBLCK, 1)

    def _release() -> None:
        global _lock_fh
        try:
            if _lock_fh is not None:
                if os.name == "nt":
                    import msvcrt

                    _lock_fh.seek(0)
                    msvcrt.locking(_lock_fh.fileno(), msvcrt.LK_UNLCK, 1)
                _lock_fh.close()
        except Exception:  # noqa: BLE001
            pass
        _lock_fh = None
        _LOCK_PATH.unlink(missing_ok=True)

    atexit.register(_release)


def counts() -> dict:
    engine = create_engine(settings.DATABASE_URL)
    with engine.connect() as conn:
        docs = conn.execute(text("select count(*) from documents")).scalar()
        chunks = conn.execute(
            text("select count(*) from document_chunks")
        ).scalar()
        by_status = dict(
            conn.execute(
                text(
                    "select ingest_status, count(*) from documents "
                    "group by ingest_status"
                )
            ).all()
        )
    qc = QdrantClient(url=settings.QDRANT_URL)
    points = 0
    if qc.collection_exists(settings.QDRANT_COLLECTION):
        points = int(
            qc.count(
                collection_name=settings.QDRANT_COLLECTION,
                exact=True,
            ).count
        )
    return {
        "documents": docs,
        "chunks": chunks,
        "by_status": by_status,
        "qdrant_points": points,
    }


def process_document(session, document_id: int) -> str:
    document = session.get(Document, document_id)
    if document is None:
        return "missing"

    if document.extension.lower() != ".pdf":
        return "skipped_non_pdf"

    if document.ingest_status in {
        "discovered",
        "parse_failed",
    }:
        parse_document(document_id, session)
        document = session.get(Document, document_id)

    # Only (re)chunk when parsed — already-chunked docs go straight to embed.
    if document and document.ingest_status == "parsed":
        chunk_document(document_id, session)
        document = session.get(Document, document_id)

    if document and document.ingest_status == "needs_ocr":
        return "needs_ocr"

    if document and document.ingest_status in {"chunked", "embedded"}:
        embed_document(document_id, session)
        return "embedded"

    document = session.get(Document, document_id)
    return document.ingest_status if document else "missing"


def embed_pending(session) -> dict:
    stats = {"ok": 0, "failed": 0}
    docs = session.scalars(
        select(Document).where(Document.ingest_status == "chunked")
    ).all()
    print(f"Embedding {len(docs)} chunked documents...")
    for doc in docs:
        try:
            embed_document(doc.id, session)
            stats["ok"] += 1
            if stats["ok"] % 5 == 0:
                print(f"  embedded {stats['ok']}/{len(docs)}")
        except Exception as exc:  # noqa: BLE001
            stats["failed"] += 1
            print(f"  FAIL embed id={doc.id}: {exc}")
            session.rollback()
    return stats


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--embed-only",
        action="store_true",
        help="Only embed documents already in chunked status",
    )
    args = parser.parse_args()

    acquire_run_lock()
    init_db()
    print("START", json.dumps(counts(), indent=2), flush=True)
    session = SessionLocal()

    try:
        if args.embed_only:
            print(embed_pending(session))
            print("END", json.dumps(counts(), indent=2))
            return 0

        print("Discovering all files under DATA_ROOT (read-only)...")
        discovered = discover_files(limit=None)
        pdfs = [
            item
            for item in discovered
            if item.classification == "allow" and item.extension == ".pdf"
        ]
        print(
            f"Discovered allow PDFs: {len(pdfs)} "
            f"(deny/skip/other omitted from ingest)"
        )

        seen_hashes: set[str] = set()
        # Preload existing hashes
        for h in session.scalars(
            select(Document.content_hash).where(Document.content_hash.is_not(None))
        ):
            if h:
                seen_hashes.add(h)

        stats = {
            "registered": 0,
            "embedded": 0,
            "needs_ocr": 0,
            "skipped_dup": 0,
            "failed": 0,
        }

        for index, item in enumerate(pdfs, start=1):
            try:
                if item.content_hash and item.content_hash in seen_hashes:
                    existing = session.scalar(
                        select(Document).where(
                            Document.content_hash == item.content_hash
                        )
                    )
                    if (
                        existing is not None
                        and existing.relative_path != item.relative_path
                    ):
                        stats["skipped_dup"] += 1
                        continue

                document = register_file(item, session)
                stats["registered"] += 1
                if document.content_hash:
                    seen_hashes.add(document.content_hash)

                if document.ingest_status == "embedded":
                    stats["embedded"] += 1
                    continue
                if document.ingest_status == "needs_ocr":
                    stats["needs_ocr"] += 1
                    continue

                outcome = process_document(session, document.id)
                if outcome == "embedded":
                    stats["embedded"] += 1
                elif outcome == "needs_ocr":
                    stats["needs_ocr"] += 1
                else:
                    stats["failed"] += 1

                if index % 10 == 0:
                    print(
                        f"[{index}/{len(pdfs)}] {stats} "
                        f"last={item.relative_path}"
                    )

            except Exception as exc:  # noqa: BLE001
                stats["failed"] += 1
                print(f"FAIL {item.relative_path}: {exc}")
                session.rollback()

        # Catch any remaining chunked-but-not-embedded
        pending = embed_pending(session)
        stats["embed_pending_pass"] = pending

        print("STATS", json.dumps(stats, indent=2))
        print("END", json.dumps(counts(), indent=2))
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
