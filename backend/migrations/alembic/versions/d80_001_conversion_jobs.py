"""Conversion jobs + processing_mode + message attachments.

Revision ID: d80_001
Revises: d70_004
Create Date: 2026-11-28
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "d80_001"
down_revision: Union[str, None] = "d70_004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE uploaded_documents
          ADD COLUMN IF NOT EXISTS processing_mode VARCHAR(16) NOT NULL DEFAULT 'di'
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_uploaded_documents_processing_mode
          ON uploaded_documents (processing_mode)
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS conversion_jobs (
            id SERIAL PRIMARY KEY,
            owner_user_id INTEGER NOT NULL REFERENCES users(id),
            client_id INTEGER NULL REFERENCES clients(id),
            conversation_id UUID NULL REFERENCES conversations(id) ON DELETE SET NULL,
            source_document_id INTEGER NOT NULL REFERENCES uploaded_documents(id) ON DELETE CASCADE,
            output_document_id INTEGER NULL REFERENCES uploaded_documents(id) ON DELETE SET NULL,
            idempotency_key VARCHAR(128) NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'queued',
            current_stage VARCHAR(32) NOT NULL DEFAULT 'queued',
            progress_percent INTEGER NOT NULL DEFAULT 0,
            retry_count INTEGER NOT NULL DEFAULT 0,
            error_code VARCHAR(64) NULL,
            error_message TEXT NULL,
            validation_status VARCHAR(32) NULL,
            validation_report_json TEXT NULL,
            page_count INTEGER NULL,
            text_pages INTEGER NULL,
            scanned_pages INTEGER NULL,
            output_checksum VARCHAR(64) NULL,
            celery_task_id VARCHAR(64) NULL,
            client_message_key VARCHAR(64) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            started_at TIMESTAMPTZ NULL,
            finished_at TIMESTAMPTZ NULL,
            expires_at TIMESTAMPTZ NULL,
            cancelled_at TIMESTAMPTZ NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_conversion_jobs_owner_idempotency
              UNIQUE (owner_user_id, idempotency_key)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_conversion_jobs_owner_user_id ON conversion_jobs (owner_user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_conversion_jobs_source_document_id ON conversion_jobs (source_document_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_conversion_jobs_conversation_id ON conversion_jobs (conversation_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_conversion_jobs_status ON conversion_jobs (status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_conversion_jobs_expires_at ON conversion_jobs (expires_at)"
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS conversation_message_attachments (
            id SERIAL PRIMARY KEY,
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            role VARCHAR(20) NOT NULL DEFAULT 'assistant',
            client_message_key VARCHAR(64) NULL,
            conversion_job_id INTEGER NULL REFERENCES conversion_jobs(id) ON DELETE SET NULL,
            uploaded_document_id INTEGER NULL REFERENCES uploaded_documents(id) ON DELETE SET NULL,
            label VARCHAR(512) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_conversation_message_attachments_conversation_id
          ON conversation_message_attachments (conversation_id)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_conversation_message_attachments_conversion_job_id
          ON conversation_message_attachments (conversion_job_id)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS conversation_message_attachments")
    op.execute("DROP TABLE IF EXISTS conversion_jobs")
    op.execute("DROP INDEX IF EXISTS ix_uploaded_documents_processing_mode")
    op.execute(
        "ALTER TABLE uploaded_documents DROP COLUMN IF EXISTS processing_mode"
    )
