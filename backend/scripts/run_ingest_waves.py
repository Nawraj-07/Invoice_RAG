"""Progressive ingest waves for CA_AGENT (writes only to Postgres/Qdrant).

Usage (from backend with PYTHONPATH):
  python scripts/run_ingest_waves.py --dry-run
  python scripts/run_ingest_waves.py --waves 10,50

Never writes under DATA_ROOT. Skips ZIPs and over_size (no hash).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running as script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal, init_db
from app.ingest.run_service import run_ingest_batch
from app.core.config import settings
from sqlalchemy import create_engine, text
from qdrant_client import QdrantClient


def point_count() -> int:
    client = QdrantClient(url=settings.QDRANT_URL)
    if not client.collection_exists(settings.QDRANT_COLLECTION):
        return 0
    return int(
        client.count(
            collection_name=settings.QDRANT_COLLECTION,
            exact=True,
        ).count
    )


def pg_counts() -> dict:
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
    return {
        "documents": docs,
        "chunks": chunks,
        "by_status": by_status,
        "qdrant_points": point_count(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--waves",
        default="10,50",
        help="Comma-separated wave limits (default 10,50)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only print dry-run summaries for each wave size",
    )
    args = parser.parse_args()
    limits = [int(x.strip()) for x in args.waves.split(",") if x.strip()]

    init_db()
    print("BEFORE", json.dumps(pg_counts(), indent=2))

    for limit in limits:
        if limit > settings.INGEST_RUN_MAX_LIMIT:
            print(
                f"SKIP wave {limit}: above INGEST_RUN_MAX_LIMIT="
                f"{settings.INGEST_RUN_MAX_LIMIT}"
            )
            continue

        session = SessionLocal()
        try:
            dry = run_ingest_batch(
                limit=limit,
                dry_run=True,
                session=session,
                wave_name=f"wave_{limit}_dry",
            )
            print(f"\n=== DRY wave limit={limit} ===")
            print(
                json.dumps(
                    {
                        k: dry[k]
                        for k in (
                            "allow_with_hash",
                            "allow_over_size_skipped",
                            "deny",
                            "skip",
                            "sample_paths",
                        )
                        if k in dry
                    },
                    indent=2,
                )
            )

            if args.dry_run:
                continue

            result = run_ingest_batch(
                limit=limit,
                dry_run=False,
                session=session,
                wave_name=f"wave_{limit}",
            )
            print(f"\n=== WRITE wave limit={limit} ===")
            print(
                json.dumps(
                    {
                        "registered": len(result.get("registered", [])),
                        "parsed": len(result.get("parsed", [])),
                        "chunked": len(result.get("chunked", [])),
                        "embedded": len(result.get("embedded", [])),
                        "skipped_duplicate_hash": len(
                            result.get("skipped_duplicate_hash", [])
                        ),
                        "errors": result.get("errors", []),
                        "progress": result.get("progress"),
                    },
                    indent=2,
                )
            )
            print("AFTER_WAVE", json.dumps(pg_counts(), indent=2))
        finally:
            session.close()

    print("\nFINAL", json.dumps(pg_counts(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
