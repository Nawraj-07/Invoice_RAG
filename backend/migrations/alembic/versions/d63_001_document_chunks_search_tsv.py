"""Add document_chunks.search_tsv + GIN index (D6.3).

Revision ID: d63_001
Revises:
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "d63_001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Additive column. Index created outside txn via SQL script CONCURRENTLY
    # when applied manually; here we create a normal GIN index (brief lock).
    op.execute(
        """
        ALTER TABLE document_chunks
          ADD COLUMN IF NOT EXISTS search_tsv tsvector
          GENERATED ALWAYS AS (to_tsvector('english', coalesce(text, ''))) STORED
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_document_chunks_search_tsv
          ON document_chunks USING GIN (search_tsv)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_search_tsv")
    op.execute("ALTER TABLE document_chunks DROP COLUMN IF EXISTS search_tsv")
