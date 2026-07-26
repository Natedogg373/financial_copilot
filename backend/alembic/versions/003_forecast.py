"""Forecast schema: category assumptions + plan insertions

Revision ID: 003_forecast
Revises: 002_net_worth_buckets
Create Date: 2026-07-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "003_forecast"
down_revision: Union[str, None] = "002_net_worth_buckets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS forecast")

    op.create_table(
        "category_assumptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("category_key", sa.String(length=128), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("flow_type", sa.String(length=32), nullable=False),
        sa.Column("trailing_avg_override", sa.Numeric(18, 4), nullable=True),
        sa.Column("trend_annual_override", sa.Numeric(9, 6), nullable=True),
        sa.Column("seasonality_override", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("user_id", "category_key", name="uq_forecast_category_assumption"),
        schema="forecast",
    )
    op.create_index(
        "ix_forecast_assumptions_user_id",
        "category_assumptions",
        ["user_id"],
        schema="forecast",
    )

    op.create_table(
        "plan_insertions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category_key", sa.String(length=128), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("flow_type", sa.String(length=32), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("amount_mode", sa.String(length=32), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        schema="forecast",
    )
    op.create_index(
        "ix_forecast_insertions_user_id",
        "plan_insertions",
        ["user_id"],
        schema="forecast",
    )


def downgrade() -> None:
    op.drop_table("plan_insertions", schema="forecast")
    op.drop_table("category_assumptions", schema="forecast")
    op.execute("DROP SCHEMA IF EXISTS forecast CASCADE")
