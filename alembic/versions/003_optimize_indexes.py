"""optimize indexes for large scale

Revision ID: 003
Revises: 002
Create Date: 2026-08-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Verify endpoint: lookup by code_hash + status (THE critical query)
    op.create_index("ix_codes_hash_status", "codes", ["code_hash", "status"], unique=False)

    # Scan event queries: tenant + result + scanned_at for sales/stats
    op.create_index("ix_scan_events_tenant_result_time", "scan_events", ["tenant_id", "result", "scanned_at"], unique=False)

    # Sales timeline: result + scanned_at
    op.create_index("ix_scan_events_result_time", "scan_events", ["result", "scanned_at"], unique=False)

    # Sales by batch: batch_id + result
    op.create_index("ix_scan_events_code_result", "scan_events", ["code_id", "result"], unique=False)

    # Batch queries: tenant_id + created_at (already has tenant_id index, add compound)
    op.create_index("ix_batches_tenant_created", "batches", ["tenant_id", "created_at"], unique=False)

    # Code batch lookups: batch_id + status for stats
    op.create_index("ix_codes_batch_status", "codes", ["batch_id", "status"], unique=False)

    # Product by tenant
    op.create_index("ix_products_tenant", "products", ["tenant_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_codes_hash_status", "codes")
    op.drop_index("ix_scan_events_tenant_result_time", "scan_events")
    op.drop_index("ix_scan_events_result_time", "scan_events")
    op.drop_index("ix_scan_events_code_result", "scan_events")
    op.drop_index("ix_batches_tenant_created", "batches")
    op.drop_index("ix_codes_batch_status", "codes")
    op.drop_index("ix_products_tenant", "products")
