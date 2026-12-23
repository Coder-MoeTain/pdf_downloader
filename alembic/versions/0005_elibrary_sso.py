"""One-time e-library SSO ticket ids.

Revision ID: 0005_elibrary_sso
Revises: 0004_longtext
Create Date: 2026-12-22
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0005_elibrary_sso"
down_revision = "0004_longtext"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "elibrary_sso_tickets" in set(inspector.get_table_names()):
        return
    op.create_table(
        "elibrary_sso_tickets",
        sa.Column("jti", sa.String(length=64), primary_key=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_elibrary_sso_tickets_expires_at", "elibrary_sso_tickets", ["expires_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "elibrary_sso_tickets" not in set(inspector.get_table_names()):
        return
    op.drop_index("ix_elibrary_sso_tickets_expires_at", table_name="elibrary_sso_tickets")
    op.drop_table("elibrary_sso_tickets")
