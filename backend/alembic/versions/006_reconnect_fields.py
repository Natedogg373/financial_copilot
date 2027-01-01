"""Add error_code on plaid_items and persistent_account_id on accounts

Revision ID: 006_reconnect_fields
Revises: 005_category_budgets
Create Date: 2027-01-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "006_reconnect_fields"
down_revision: Union[str, None] = "005_category_budgets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "plaid_items",
        sa.Column("error_code", sa.String(length=64), nullable=True),
        schema="core",
    )
    op.add_column(
        "accounts",
        sa.Column("persistent_account_id", sa.String(length=128), nullable=True),
        schema="core",
    )
    op.create_index(
        "ix_core_accounts_persistent_account_id",
        "accounts",
        ["persistent_account_id"],
        schema="core",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_core_accounts_persistent_account_id",
        table_name="accounts",
        schema="core",
    )
    op.drop_column("accounts", "persistent_account_id", schema="core")
    op.drop_column("plaid_items", "error_code", schema="core")
