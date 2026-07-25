"""empty message

Revision ID: 001_initial
Revises:
Create Date: 2026-07-25
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS raw")
    op.execute("CREATE SCHEMA IF NOT EXISTS core")
    op.execute("CREATE SCHEMA IF NOT EXISTS mart")

    op.create_table(
        "payloads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("plaid_item_id", sa.String(length=128), nullable=True),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        schema="raw",
    )
    op.create_index("ix_raw_payloads_user_id", "payloads", ["user_id"], schema="raw")
    op.create_index("ix_raw_payloads_plaid_item_id", "payloads", ["plaid_item_id"], schema="raw")

    op.create_table(
        "sync_cursors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plaid_item_id", sa.String(length=128), nullable=False),
        sa.Column("cursor_type", sa.String(length=64), nullable=False),
        sa.Column("cursor_value", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("plaid_item_id", "cursor_type", name="uq_raw_sync_cursor"),
        schema="raw",
    )
    op.create_index("ix_raw_sync_cursors_plaid_item_id", "sync_cursors", ["plaid_item_id"], schema="raw")

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("email"),
        schema="core",
    )

    op.create_table(
        "plaid_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("plaid_item_id", sa.String(length=128), nullable=False),
        sa.Column("access_token_encrypted", sa.Text(), nullable=False),
        sa.Column("institution_id", sa.String(length=64), nullable=True),
        sa.Column("institution_name", sa.String(length=255), nullable=True),
        sa.Column("products", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("plaid_item_id"),
        schema="core",
    )
    op.create_index("ix_core_plaid_items_user_id", "plaid_items", ["user_id"], schema="core")

    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("core.plaid_items.id"), nullable=False),
        sa.Column("plaid_account_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("official_name", sa.String(length=255), nullable=True),
        sa.Column("mask", sa.String(length=16), nullable=True),
        sa.Column("type", sa.String(length=64), nullable=False),
        sa.Column("subtype", sa.String(length=64), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("current_balance", sa.Numeric(18, 4), nullable=True),
        sa.Column("available_balance", sa.Numeric(18, 4), nullable=True),
        sa.Column("credit_limit", sa.Numeric(18, 4), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("raw_balances", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("plaid_account_id", name="uq_core_plaid_account"),
        schema="core",
    )
    op.create_index("ix_core_accounts_user_id", "accounts", ["user_id"], schema="core")
    op.create_index("ix_core_accounts_item_id", "accounts", ["item_id"], schema="core")

    op.create_table(
        "securities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plaid_security_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=512), nullable=True),
        sa.Column("ticker_symbol", sa.String(length=32), nullable=True),
        sa.Column("cusip", sa.String(length=16), nullable=True),
        sa.Column("isin", sa.String(length=16), nullable=True),
        sa.Column("type", sa.String(length=64), nullable=True),
        sa.Column("close_price", sa.Numeric(18, 6), nullable=True),
        sa.Column("iso_currency_code", sa.String(length=8), nullable=True),
        sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.UniqueConstraint("plaid_security_id", name="uq_core_plaid_security"),
        schema="core",
    )
    op.create_index("ix_core_securities_ticker", "securities", ["ticker_symbol"], schema="core")

    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("core.accounts.id"), nullable=False),
        sa.Column("plaid_transaction_id", sa.String(length=128), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("iso_currency_code", sa.String(length=8), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("authorized_date", sa.Date(), nullable=True),
        sa.Column("name", sa.String(length=512), nullable=True),
        sa.Column("merchant_name", sa.String(length=255), nullable=True),
        sa.Column("pending", sa.Boolean(), nullable=False),
        sa.Column("category", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("personal_finance_category", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("payment_channel", sa.String(length=64), nullable=True),
        sa.Column("transaction_type", sa.String(length=64), nullable=True),
        sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("plaid_transaction_id", name="uq_core_plaid_txn"),
        schema="core",
    )
    op.create_index("ix_core_transactions_user_id", "transactions", ["user_id"], schema="core")
    op.create_index("ix_core_transactions_account_id", "transactions", ["account_id"], schema="core")
    op.create_index("ix_core_transactions_date", "transactions", ["date"], schema="core")

    op.create_table(
        "investment_holdings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("core.accounts.id"), nullable=False),
        sa.Column("security_id", sa.Integer(), sa.ForeignKey("core.securities.id"), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 8), nullable=True),
        sa.Column("institution_price", sa.Numeric(18, 6), nullable=True),
        sa.Column("institution_value", sa.Numeric(18, 4), nullable=True),
        sa.Column("cost_basis", sa.Numeric(18, 4), nullable=True),
        sa.Column("iso_currency_code", sa.String(length=8), nullable=True),
        sa.Column("as_of", sa.Date(), nullable=True),
        sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("account_id", "security_id", name="uq_core_holding"),
        schema="core",
    )
    op.create_index("ix_core_holdings_user_id", "investment_holdings", ["user_id"], schema="core")
    op.create_index("ix_core_holdings_account_id", "investment_holdings", ["account_id"], schema="core")
    op.create_index("ix_core_holdings_security_id", "investment_holdings", ["security_id"], schema="core")

    op.create_table(
        "credit_liabilities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("core.accounts.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("last_statement_balance", sa.Numeric(18, 4), nullable=True),
        sa.Column("minimum_payment_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("next_payment_due_date", sa.Date(), nullable=True),
        sa.Column("aprs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_overdue", sa.Boolean(), nullable=True),
        sa.Column("raw", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("account_id"),
        schema="core",
    )
    op.create_index("ix_core_credit_liabilities_user_id", "credit_liabilities", ["user_id"], schema="core")

    op.create_table(
        "account_balances_daily",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("account_type", sa.String(length=64), nullable=False),
        sa.Column("current_balance", sa.Numeric(18, 4), nullable=True),
        sa.Column("available_balance", sa.Numeric(18, 4), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.UniqueConstraint("account_id", "as_of_date", name="uq_mart_balance_daily"),
        schema="mart",
    )
    op.create_index("ix_mart_balances_user_id", "account_balances_daily", ["user_id"], schema="mart")
    op.create_index("ix_mart_balances_account_id", "account_balances_daily", ["account_id"], schema="mart")

    op.create_table(
        "spending_by_category_monthly",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("year_month", sa.String(length=7), nullable=False),
        sa.Column("category", sa.String(length=255), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("txn_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint("user_id", "year_month", "category", "account_id", name="uq_mart_spend_cat"),
        schema="mart",
    )
    op.create_index("ix_mart_spend_user_id", "spending_by_category_monthly", ["user_id"], schema="mart")
    op.create_index("ix_mart_spend_ym", "spending_by_category_monthly", ["year_month"], schema="mart")

    op.create_table(
        "net_worth_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("assets", sa.Numeric(18, 4), nullable=False),
        sa.Column("liabilities", sa.Numeric(18, 4), nullable=False),
        sa.Column("net_worth", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("user_id", "as_of_date", name="uq_mart_net_worth"),
        schema="mart",
    )
    op.create_index("ix_mart_net_worth_user_id", "net_worth_snapshots", ["user_id"], schema="mart")

    op.create_table(
        "cashflow_monthly",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("year_month", sa.String(length=7), nullable=False),
        sa.Column("inflow", sa.Numeric(18, 4), nullable=False),
        sa.Column("outflow", sa.Numeric(18, 4), nullable=False),
        sa.Column("net", sa.Numeric(18, 4), nullable=False),
        sa.UniqueConstraint("user_id", "year_month", name="uq_mart_cashflow"),
        schema="mart",
    )
    op.create_index("ix_mart_cashflow_user_id", "cashflow_monthly", ["user_id"], schema="mart")
    op.create_index("ix_mart_cashflow_ym", "cashflow_monthly", ["year_month"], schema="mart")


def downgrade() -> None:
    op.drop_table("cashflow_monthly", schema="mart")
    op.drop_table("net_worth_snapshots", schema="mart")
    op.drop_table("spending_by_category_monthly", schema="mart")
    op.drop_table("account_balances_daily", schema="mart")
    op.drop_table("credit_liabilities", schema="core")
    op.drop_table("investment_holdings", schema="core")
    op.drop_table("transactions", schema="core")
    op.drop_table("securities", schema="core")
    op.drop_table("accounts", schema="core")
    op.drop_table("plaid_items", schema="core")
    op.drop_table("users", schema="core")
    op.drop_table("sync_cursors", schema="raw")
    op.drop_table("payloads", schema="raw")
    op.execute("DROP SCHEMA IF EXISTS mart CASCADE")
    op.execute("DROP SCHEMA IF EXISTS core CASCADE")
    op.execute("DROP SCHEMA IF EXISTS raw CASCADE")
