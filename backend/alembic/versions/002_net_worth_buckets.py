"""Add liquid_assets and retirement_assets to mart.net_worth_snapshots

Revision ID: 002_net_worth_buckets
Revises: 001_initial
Create Date: 2026-07-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002_net_worth_buckets"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "net_worth_snapshots",
        sa.Column(
            "liquid_assets",
            sa.Numeric(18, 4),
            nullable=False,
            server_default="0",
        ),
        schema="mart",
    )
    op.add_column(
        "net_worth_snapshots",
        sa.Column(
            "retirement_assets",
            sa.Numeric(18, 4),
            nullable=False,
            server_default="0",
        ),
        schema="mart",
    )


def downgrade() -> None:
    op.drop_column("net_worth_snapshots", "retirement_assets", schema="mart")
    op.drop_column("net_worth_snapshots", "liquid_assets", schema="mart")
