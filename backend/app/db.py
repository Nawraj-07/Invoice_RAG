
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def get_session() -> Session:
    return SessionLocal()


def init_db() -> None:
    from app.models.document import Base
    from app.models.document_page import DocumentPage  # noqa: F401
    from app.models.document_chunk import DocumentChunk  # noqa: F401
    from app.models.ingest_progress import IngestProgress  # noqa: F401

    Base.metadata.create_all(engine)
