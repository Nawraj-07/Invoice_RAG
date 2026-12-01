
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
    # Document Intelligence tenancy + upload lifecycle (create_all for local;
    # production FTS generated columns still require Alembic d70_003).
    from app.models.user import ApiKey, User  # noqa: F401
    from app.models.bootstrap_state import BootstrapState  # noqa: F401
    from app.models.client import Client, ClientMember  # noqa: F401
    from app.models.conversation import Conversation, ConversationMessage  # noqa: F401
    from app.models.chat_feedback import ChatFeedback  # noqa: F401
    from app.models.uploaded_document import (  # noqa: F401
        ConversationDocument,
        DocumentProcessingJob,
        UploadedDocument,
        UploadedDocumentChunk,
        UploadedDocumentPage,
    )
    from app.models.conversion_job import (  # noqa: F401
        ConversationMessageAttachment,
        ConversionJob,
    )

    Base.metadata.create_all(engine)
