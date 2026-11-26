
from sqlalchemy import func, select

from app.db import SessionLocal, init_db
from app.ingest.discover import discover_files
from app.ingest.registry import register_file
from app.models.document import Document


def main():
    init_db()

    discovered_files = discover_files(limit=5)

    found = next(
        (
            item
            for item in discovered_files
            if item.classification == "allow"
            and isinstance(item.content_hash, str)
            and item.content_hash
        ),
        None,
    )

    if found is None:
        raise RuntimeError("No eligible file with a valid hash was found.")

    session = SessionLocal()

    try:
        first = register_file(found, session)

        print("First registration:")
        print("ID:", first.id)
        print("Path:", first.relative_path)
        print("Hash:", first.content_hash)
        print("Status:", first.ingest_status)

        second = register_file(found, session)

        print("\nSecond registration:")
        print("ID:", second.id)

        row_count = session.scalar(
            select(func.count()).select_from(Document)
        )

        print("\nTotal document rows:", row_count)

    finally:
        session.close()


if __name__ == "__main__":
    main()
