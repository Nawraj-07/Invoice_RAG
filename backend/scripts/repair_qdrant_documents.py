"""Repair Qdrant consistency for explicit document IDs only.

Default is dry-run (inspect + report). Pass ``--execute`` to re-embed via
``embed_document`` (embed → delete-by-document → upsert) and verify.

Never selects the full corpus automatically. Never touches ``rag_docs`` or
``D:\\data\\qdrant_db``.

Usage (dry-run):
  set PYTHONPATH=backend
  python backend/scripts/repair_qdrant_documents.py --ids 1,179,496,81

Usage (execute — requires explicit approval):
  python backend/scripts/repair_qdrant_documents.py --ids 1,179,496 --execute
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.db import SessionLocal, init_db
from app.ingest.repair_qdrant import repair_documents


# From docs/FINAL_READINESS_AUDIT.md §C1 (q > pg extras) + §C2/C3.
AUDIT_ORPHAN_DOC_IDS = [
    149, 129, 131, 177, 142, 156, 112, 113, 109, 172,
    176, 167, 141, 166, 168, 125, 102, 108, 81, 83,
    174, 121, 157, 84,
]
AUDIT_ZERO_VECTOR_DOC_IDS = [1, 179]
AUDIT_PENDING_CHUNKED_DOC_IDS = [496]
PROPOSED_TARGET_IDS = (
    AUDIT_ZERO_VECTOR_DOC_IDS
    + AUDIT_PENDING_CHUNKED_DOC_IDS
    + AUDIT_ORPHAN_DOC_IDS
)


def parse_ids(raw: str) -> list[int]:
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if not parts:
        raise argparse.ArgumentTypeError(
            "--ids must list at least one document ID"
        )
    ids: list[int] = []
    for part in parts:
        try:
            value = int(part)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(
                f"Invalid document ID '{part}'"
            ) from exc
        if value <= 0:
            raise argparse.ArgumentTypeError(
                f"Document ID must be positive, got {value}"
            )
        ids.append(value)
    return ids


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Inspect/repair Qdrant consistency for explicit document IDs. "
            "Dry-run unless --execute is passed."
        )
    )
    parser.add_argument(
        "--ids",
        type=parse_ids,
        required=True,
        help="Comma-separated document IDs (required; no auto-select).",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform embed/delete/upsert. Without this flag, dry-run only.",
    )
    parser.add_argument(
        "--print-proposed-ids",
        action="store_true",
        help="Print audit-proposed target IDs and exit (no DB/Qdrant).",
    )
    args = parser.parse_args(argv)

    if args.print_proposed_ids:
        print(",".join(str(i) for i in PROPOSED_TARGET_IDS))
        return 0

    if settings.QDRANT_COLLECTION == "rag_docs":
        print("ABORT: refusing legacy rag_docs collection.", flush=True)
        return 2

    mode = "EXECUTE" if args.execute else "DRY-RUN"
    print(
        f"MODE={mode} collection={settings.QDRANT_COLLECTION} "
        f"ids={args.ids}",
        flush=True,
    )

    init_db()
    session = SessionLocal()
    try:
        reports = repair_documents(
            session,
            args.ids,
            execute=args.execute,
        )
    finally:
        session.close()

    payload = [report.to_dict() for report in reports]
    print(json.dumps(payload, indent=2), flush=True)

    failed = [r for r in reports if not r.success]
    if failed:
        print(
            f"SUMMARY failed={len(failed)} ok={len(reports) - len(failed)} "
            f"total={len(reports)}",
            flush=True,
        )
        return 1

    print(
        f"SUMMARY failed=0 ok={len(reports)} total={len(reports)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
