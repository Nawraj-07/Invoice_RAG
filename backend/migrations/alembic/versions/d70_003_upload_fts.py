"""FTS for uploaded_document_chunks.

Revision ID: d70_003
Revises: d70_002
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "d70_003"
down_revision: Union[str, None] = "d70_002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE uploaded_document_chunks
          ADD COLUMN IF NOT EXISTS search_tsv tsvector
          GENERATED ALWAYS AS (to_tsvector('english', coalesce(text, ''))) STORED
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_uploaded_document_chunks_search_tsv
          ON uploaded_document_chunks USING GIN (search_tsv)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_uploaded_document_chunks_search_tsv")
    op.execute(
        "ALTER TABLE uploaded_document_chunks DROP COLUMN IF EXISTS search_tsv"
    )
