"""Uploaded document lifecycle tables.

Revision ID: d70_002
Revises: d70_001
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "d70_002"
down_revision: Union[str, None] = "d70_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS uploaded_documents (
            id SERIAL PRIMARY KEY,
            owner_user_id INTEGER NOT NULL REFERENCES users(id),
            client_id INTEGER NULL REFERENCES clients(id),
            scope VARCHAR(16) NOT NULL,
            original_filename VARCHAR(512) NOT NULL,
            stored_path VARCHAR(1024) NOT NULL,
            mime_type VARCHAR(128) NOT NULL,
            size_bytes BIGINT NOT NULL,
            page_count INTEGER NULL,
            content_hash VARCHAR(64) NULL,
            classification VARCHAR(64) NULL,
            status VARCHAR(32) NOT NULL,
            error_message TEXT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_uploaded_documents_owner_user_id ON uploaded_documents (owner_user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_uploaded_documents_client_id ON uploaded_documents (client_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_uploaded_documents_scope ON uploaded_documents (scope)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_uploaded_documents_status ON uploaded_documents (status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_uploaded_documents_expires_at ON uploaded_documents (expires_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_uploaded_documents_content_hash ON uploaded_documents (content_hash)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_uploaded_documents_owner_status ON uploaded_documents (owner_user_id, status)"
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS uploaded_document_pages (
            id SERIAL PRIMARY KEY,
            uploaded_document_id INTEGER NOT NULL REFERENCES uploaded_documents(id) ON DELETE CASCADE,
            page_number INTEGER NOT NULL,
            text TEXT NOT NULL DEFAULT '',
            char_count INTEGER NOT NULL DEFAULT 0,
            extra_json TEXT NULL,
            CONSTRAINT uq_uploaded_document_pages_doc_page UNIQUE (uploaded_document_id, page_number)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_uploaded_document_pages_doc_id
          ON uploaded_document_pages (uploaded_document_id)
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS uploaded_document_chunks (
            id SERIAL PRIMARY KEY,
            uploaded_document_id INTEGER NOT NULL REFERENCES uploaded_documents(id) ON DELETE CASCADE,
            page_number INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            text TEXT NOT NULL,
            char_count INTEGER NOT NULL,
            qdrant_point_id INTEGER NULL,
            CONSTRAINT uq_uploaded_document_chunks_doc_page_idx
              UNIQUE (uploaded_document_id, page_number, chunk_index)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_uploaded_document_chunks_doc_id
          ON uploaded_document_chunks (uploaded_document_id)
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS document_processing_jobs (
            id SERIAL PRIMARY KEY,
            uploaded_document_id INTEGER NOT NULL REFERENCES uploaded_documents(id) ON DELETE CASCADE,
            celery_task_id VARCHAR(64) NULL,
            stage VARCHAR(32) NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            error TEXT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_document_processing_jobs_doc_id
          ON document_processing_jobs (uploaded_document_id)
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS conversation_documents (
            id SERIAL PRIMARY KEY,
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            uploaded_document_id INTEGER NOT NULL REFERENCES uploaded_documents(id) ON DELETE CASCADE,
            attached_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_conversation_documents_conv_doc
              UNIQUE (conversation_id, uploaded_document_id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_conversation_documents_conversation_id
          ON conversation_documents (conversation_id)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_conversation_documents_uploaded_document_id
          ON conversation_documents (uploaded_document_id)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS conversation_documents")
    op.execute("DROP TABLE IF EXISTS document_processing_jobs")
    op.execute("DROP TABLE IF EXISTS uploaded_document_chunks")
    op.execute("DROP TABLE IF EXISTS uploaded_document_pages")
    op.execute("DROP TABLE IF EXISTS uploaded_documents")
