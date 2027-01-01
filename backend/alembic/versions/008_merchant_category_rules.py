"""Merchant category rules and per-transaction overrides

Revision ID: 008_merchant_rules
Revises: 007_illiquid_hidden
Create Date: 2027-01-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "008_merchant_rules"
down_revision: Union[str, None] = "007_illiquid_hidden"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "merchant_category_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("pattern", sa.String(length=255), nullable=False),
        sa.Column("match_type", sa.String(length=16), nullable=False),
        sa.Column("category_key", sa.String(length=128), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "user_id", "pattern", "match_type", name="uq_core_merchant_category_rule"
        ),
        schema="core",
    )
    op.create_index(
        "ix_core_merchant_category_rules_user_id",
        "merchant_category_rules",
        ["user_id"],
        schema="core",
    )

    # Stored apart from Plaid payload columns so sync upserts never erase it.
    op.create_table(
        "transaction_category_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column(
            "transaction_id",
            sa.Integer(),
            sa.ForeignKey("core.transactions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("plaid_transaction_id", sa.String(length=128), nullable=True),
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("txn_date", sa.Date(), nullable=True),
        sa.Column("name_normalized", sa.String(length=512), nullable=True),
        sa.Column("category_key", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        schema="core",
    )
    op.create_index(
        "ix_core_txn_cat_override_user_id",
        "transaction_category_overrides",
        ["user_id"],
        schema="core",
    )
    op.create_index(
        "ix_core_txn_cat_override_plaid_id",
        "transaction_category_overrides",
        ["plaid_transaction_id"],
        schema="core",
    )
    op.create_index(
        "ix_core_txn_cat_override_txn_id",
        "transaction_category_overrides",
        ["transaction_id"],
        unique=True,
        schema="core",
    )


def downgrade() -> None:
    op.drop_table("transaction_category_overrides", schema="core")
    op.drop_table("merchant_category_rules", schema="core")
