"""Upload lifecycle tables — isolated from firm corpus documents.* tables."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.document import Base


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    client_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("clients.id"),
        nullable=True,
        index=True,
    )
    # chat | client
    scope: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    # di | conversion | both — default di preserves Document Intelligence behaviour
    processing_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="di",
        server_default="di",
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # uploaded | stored | validating | processing | ready | failed | expired
    # stored = conversion-only after clean scan (not DI-embedded)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class UploadedDocumentPage(Base):
    __tablename__ = "uploaded_document_pages"
    __table_args__ = (
        UniqueConstraint(
            "uploaded_document_id",
            "page_number",
            name="uq_uploaded_document_pages_doc_page",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uploaded_document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("uploaded_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extra_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class UploadedDocumentChunk(Base):
    __tablename__ = "uploaded_document_chunks"
    __table_args__ = (
        UniqueConstraint(
            "uploaded_document_id",
            "page_number",
            "chunk_index",
            name="uq_uploaded_document_chunks_doc_page_idx",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uploaded_document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("uploaded_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    qdrant_point_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class DocumentProcessingJob(Base):
    __tablename__ = "document_processing_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uploaded_document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("uploaded_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    celery_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # validate | extract | chunk | embed | purge
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    # pending | running | succeeded | failed
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ConversationDocument(Base):
    __tablename__ = "conversation_documents"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "uploaded_document_id",
            name="uq_conversation_documents_conv_doc",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("uploaded_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attached_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
