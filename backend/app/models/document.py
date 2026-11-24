
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    relative_path: Mapped[str] = mapped_column(
        String(1024),
        unique=True,
        nullable=False,
    )

    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    extension: Mapped[str] = mapped_column(String(20), nullable=False)

    content_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    hash_skipped_reason: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    ingest_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # statute | rules | guidance_note | sample | template | other
    doc_type: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
