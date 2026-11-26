"""Tenancy tables: users, api_keys, clients, client_members, conversations.

Revision ID: d70_001
Revises: d63_001
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "d70_001"
down_revision: Union[str, None] = "d63_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            display_name VARCHAR(255) NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS api_keys (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            key_hash VARCHAR(64) NOT NULL UNIQUE,
            key_prefix VARCHAR(12) NOT NULL,
            label VARCHAR(120) NOT NULL DEFAULT 'default',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            revoked_at TIMESTAMPTZ NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_api_keys_user_id ON api_keys (user_id)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS clients (
            id SERIAL PRIMARY KEY,
            owner_user_id INTEGER NOT NULL REFERENCES users(id),
            name VARCHAR(255) NOT NULL,
            external_ref VARCHAR(255) NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_clients_owner_user_id ON clients (owner_user_id)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS client_members (
            id SERIAL PRIMARY KEY,
            client_id INTEGER NOT NULL REFERENCES clients(id),
            user_id INTEGER NOT NULL REFERENCES users(id),
            role VARCHAR(32) NOT NULL DEFAULT 'viewer',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_client_members_client_user UNIQUE (client_id, user_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_client_members_client_id ON client_members (client_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_client_members_user_id ON client_members (user_id)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id UUID PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            client_id INTEGER NULL REFERENCES clients(id),
            title VARCHAR(255) NOT NULL DEFAULT 'New chat',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations (user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_conversations_client_id ON conversations (client_id)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS conversation_messages (
            id SERIAL PRIMARY KEY,
            conversation_id UUID NOT NULL REFERENCES conversations(id),
            role VARCHAR(20) NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_conversation_messages_conversation_id
          ON conversation_messages (conversation_id)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS conversation_messages")
    op.execute("DROP TABLE IF EXISTS conversations")
    op.execute("DROP TABLE IF EXISTS client_members")
    op.execute("DROP TABLE IF EXISTS clients")
    op.execute("DROP TABLE IF EXISTS api_keys")
    op.execute("DROP TABLE IF EXISTS users")
