"""Retirement plan assumptions (contribution + growth)

Revision ID: 004_retirement_assumptions
Revises: 003_forecast
Create Date: 2026-07-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "004_retirement_assumptions"
down_revision: Union[str, None] = "003_forecast"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "retirement_assumptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("contribution_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column(
            "contribution_cadence",
            sa.String(length=16),
            nullable=False,
            server_default="monthly",
        ),
        sa.Column("growth_annual_override", sa.Numeric(9, 6), nullable=True),
        sa.Column(
            "fund_from_liquid",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("user_id", name="uq_forecast_retirement_assumption_user"),
        schema="forecast",
    )
    op.create_index(
        "ix_forecast_retirement_assumptions_user_id",
        "retirement_assumptions",
        ["user_id"],
        schema="forecast",
    )


def downgrade() -> None:
    op.drop_table("retirement_assumptions", schema="forecast")
