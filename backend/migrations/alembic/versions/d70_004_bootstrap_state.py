"""Single-use bootstrap_state table; mark consumed if users already exist.

Revision ID: d70_004
Revises: d70_003
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "d70_004"
down_revision: Union[str, None] = "d70_003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS bootstrap_state (
            id INTEGER PRIMARY KEY,
            consumed_at TIMESTAMPTZ NULL,
            consumed_by_user_id INTEGER NULL,
            note VARCHAR(255) NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT bootstrap_state_singleton CHECK (id = 1)
        )
        """
    )
    # Seed singleton row (not consumed).
    op.execute(
        """
        INSERT INTO bootstrap_state (id, consumed_at, note)
        VALUES (1, NULL, 'initialized')
        ON CONFLICT (id) DO NOTHING
        """
    )
    # If users already exist from prior acceptance testing, consume bootstrap
    # so the token cannot create more unrestricted accounts.
    op.execute(
        """
        UPDATE bootstrap_state
        SET consumed_at = NOW(),
            note = 'consumed_existing_users',
            consumed_by_user_id = (
                SELECT id FROM users ORDER BY id ASC LIMIT 1
            ),
            updated_at = NOW()
        WHERE id = 1
          AND consumed_at IS NULL
          AND EXISTS (SELECT 1 FROM users LIMIT 1)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS bootstrap_state")
