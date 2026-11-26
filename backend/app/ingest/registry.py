
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ingest.discover import DiscoveredFile
from app.models.document import Document


def register_file(found: DiscoveredFile, session: Session) -> Document:
    """Register an allowlisted file idempotently by ``relative_path``.

    Uses a preliminary SELECT for the common case, then catches unique
    constraint races (IntegrityError) and returns the existing row without
    overwriting metadata or ``ingest_status``.
    """
    if found.classification != "allow":
        raise ValueError(
            f"Cannot register file with classification: {found.classification}"
        )

    existing = session.scalar(
        select(Document).where(
            Document.relative_path == found.relative_path
        )
    )

    if existing is not None:
        return existing

    document = Document(
        relative_path=found.relative_path,
        size_bytes=found.size_bytes,
        extension=found.extension,
        content_hash=found.content_hash,
        hash_skipped_reason=found.hash_skipped_reason,
        ingest_status="discovered",
    )

    try:
        session.add(document)
        session.commit()
        session.refresh(document)
        return document
    except IntegrityError:
        session.rollback()
        raced = session.scalar(
            select(Document).where(
                Document.relative_path == found.relative_path
            )
        )
        if raced is None:
            raise
        return raced
    except Exception:
        session.rollback()
        raise
