"""Monthly category budget goals

Revision ID: 005_category_budgets
Revises: 004_retirement_assumptions
Create Date: 2026-08-06
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "005_category_budgets"
down_revision: Union[str, None] = "004_retirement_assumptions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "category_budgets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("category_key", sa.String(length=128), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("user_id", "category_key", name="uq_forecast_category_budget"),
        schema="forecast",
    )
    op.create_index(
        "ix_forecast_category_budgets_user_id",
        "category_budgets",
        ["user_id"],
        schema="forecast",
    )


def downgrade() -> None:
    op.drop_table("category_budgets", schema="forecast")
