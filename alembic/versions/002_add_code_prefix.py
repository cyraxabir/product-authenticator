"""add code_prefix to batches

Revision ID: 002
Revises: 001
Create Date: 2026-08-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = [c["name"] for c in inspector.get_columns("batches")]
    if "code_prefix" not in columns:
        op.add_column(
            "batches",
            sa.Column("code_prefix", sa.String(16), nullable=False, server_default="ACME"),
        )


def downgrade() -> None:
    op.drop_column("batches", "code_prefix")
