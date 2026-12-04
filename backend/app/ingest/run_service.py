"""Batch ingest orchestration with configurable wave limits."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ingest.discover import discover_files
from app.ingest.registry import register_file
from app.ingest.parse_service import parse_document
from app.ingest.chunk_service import chunk_document
from app.ingest.embed_service import embed_document
from app.models.document import Document
from app.models.ingest_progress import IngestProgress


def run_ingest_batch(
    *,
    limit: int,
    dry_run: bool,
    session: Session,
    wave_name: str = "sync_run",
) -> dict:
    """Discover and optionally register/parse/chunk/embed up to ``limit`` files.

    Skips files without a content hash (e.g. over_size). PDFs only for
    parse/chunk/embed. Dedupes by existing ``content_hash`` (canonical first).
    """
    max_limit = settings.INGEST_RUN_MAX_LIMIT
    if limit < 1 or limit > max_limit:
        raise ValueError(
            f"limit must be between 1 and {max_limit} for batch ingest."
        )

    discovered = discover_files(limit=limit)
    allow_hashed = [
        item
        for item in discovered
        if item.classification == "allow" and item.content_hash
    ]
    allow_over_size = [
        item
        for item in discovered
        if item.classification == "allow"
        and item.hash_skipped_reason == "over_size"
    ]

    summary: dict = {
        "mode": "dry_run" if dry_run else "write",
        "database_writes": not dry_run,
        "wave_name": wave_name,
        "limit": limit,
        "max_limit": max_limit,
        "discovered_total": len(discovered),
        "allow_with_hash": len(allow_hashed),
        "allow_over_size_skipped": len(allow_over_size),
        "deny": sum(1 for item in discovered if item.classification == "deny"),
        "skip": sum(1 for item in discovered if item.classification == "skip"),
        "registered": [],
        "skipped_duplicate_hash": [],
        "parsed": [],
        "chunked": [],
        "embedded": [],
        "embed_skipped": [],
        "errors": [],
    }

    if dry_run:
        summary["sample_paths"] = [
            item.relative_path for item in allow_hashed[:10]
        ]
        return summary

    progress = IngestProgress(
        wave_name=wave_name,
        status="running",
        limit_requested=limit,
        total=len(allow_hashed),
        completed=0,
        skipped=0,
        failed=0,
    )
    session.add(progress)
    session.commit()
    session.refresh(progress)

    for item in allow_hashed:
        try:
            if item.content_hash:
                existing_hash = session.scalar(
                    select(Document).where(
                        Document.content_hash == item.content_hash
                    )
                )
                if (
                    existing_hash is not None
                    and existing_hash.relative_path != item.relative_path
                ):
                    summary["skipped_duplicate_hash"].append(
                        {
                            "relative_path": item.relative_path,
                            "canonical_id": existing_hash.id,
                            "canonical_path": existing_hash.relative_path,
                        }
                    )
                    progress.skipped += 1
                    session.commit()
                    continue

            document = register_file(item, session)
            summary["registered"].append(
                {
                    "id": document.id,
                    "relative_path": document.relative_path,
                    "ingest_status": document.ingest_status,
                }
            )
        except Exception as exc:  # noqa: BLE001
            summary["errors"].append(
                {
                    "relative_path": item.relative_path,
                    "stage": "register",
                    "error": str(exc),
                }
            )
            progress.failed += 1
            session.commit()

    registered_ids = [row["id"] for row in summary["registered"]]
    for document_id in registered_ids:
        document = session.get(Document, document_id)
        if document is None:
            continue

        try:
            if document.extension.lower() != ".pdf":
                progress.skipped += 1
                session.commit()
                continue

            if document.content_hash is None:
                progress.skipped += 1
                session.commit()
                continue

            if document.ingest_status in {
                "discovered",
                "parsed",
                "parse_failed",
            }:
                parse_result = parse_document(document_id, session)
                summary["parsed"].append(parse_result)

            document = session.get(Document, document_id)
            if document and document.ingest_status in {"parsed", "chunked"}:
                chunk_result = chunk_document(document_id, session)
                summary["chunked"].append(chunk_result)

            document = session.get(Document, document_id)
            if document and document.ingest_status in {"chunked", "embedded"}:
                # Already-embedded + complete Qdrant → skip OpenAI (force=False).
                embed_result = embed_document(document_id, session, force=False)
                if embed_result.get("skipped"):
                    summary["embed_skipped"].append(embed_result)
                else:
                    summary["embedded"].append(embed_result)

            progress.completed += 1
            session.commit()

        except Exception as exc:  # noqa: BLE001
            summary["errors"].append(
                {
                    "document_id": document_id,
                    "stage": "pipeline",
                    "error": str(exc),
                }
            )
            progress.failed += 1
            session.commit()

    progress.status = "completed"
    progress.detail_json = json.dumps(
        {
            "embedded": len(summary["embedded"]),
            "errors": len(summary["errors"]),
            "skipped_duplicate_hash": len(summary["skipped_duplicate_hash"]),
        }
    )
    session.commit()
    summary["progress_id"] = progress.id
    summary["progress"] = {
        "completed": progress.completed,
        "skipped": progress.skipped,
        "failed": progress.failed,
        "total": progress.total,
        "status": progress.status,
    }
    return summary
