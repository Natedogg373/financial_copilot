"""Tax schema: years, documents (bytea files), items, ISO exercises

Revision ID: 009_tax_schema
Revises: 008_merchant_rules
Create Date: 2027-01-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "009_tax_schema"
down_revision: Union[str, None] = "008_merchant_rules"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def _schema() -> str | None:
    return None if _sqlite() else "tax"


def _user_fk():
    return None if _sqlite() else sa.ForeignKey("core.users.id")


def _jsonb():
    if _sqlite():
        return sa.JSON()
    return postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    schema = _schema()
    if not _sqlite():
        op.execute("CREATE SCHEMA IF NOT EXISTS tax")
        op.execute("GRANT USAGE, CREATE ON SCHEMA tax TO CURRENT_USER")

    op.create_table(
        "tax_years",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="preparing"),
        sa.Column("filing_method", sa.String(length=64), nullable=True),
        sa.Column("states", _jsonb(), nullable=True),
        sa.Column("filed_date", sa.Date(), nullable=True),
        sa.Column("accepted_date", sa.Date(), nullable=True),
        sa.Column("refund_or_owed", sa.Numeric(18, 2), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.UniqueConstraint("user_id", "year", name="uq_tax_year_user"),
        schema=schema,
    )
    op.create_index("ix_tax_years_user_id", "tax_years", ["user_id"], schema=schema)

    op.create_table(
        "tax_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("form_type", sa.String(length=64), nullable=False),
        sa.Column("issuer", sa.String(length=255), nullable=True),
        sa.Column("account_hint", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="expected"),
        sa.Column("expected_by", sa.Date(), nullable=True),
        sa.Column("received_date", sa.Date(), nullable=True),
        sa.Column("key_amounts", _jsonb(), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=True),
        sa.Column("filename", sa.String(length=255), nullable=True),
        sa.Column("mime", sa.String(length=128), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("size", sa.Integer(), nullable=True),
        sa.Column("file_bytes", sa.LargeBinary(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        schema=schema,
    )
    op.create_index("ix_tax_documents_user_id", "tax_documents", ["user_id"], schema=schema)
    op.create_index("ix_tax_documents_year", "tax_documents", ["year"], schema=schema)

    op.create_table(
        "tax_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="info"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        schema=schema,
    )
    op.create_index("ix_tax_items_user_id", "tax_items", ["user_id"], schema=schema)
    op.create_index("ix_tax_items_year", "tax_items", ["year"], schema=schema)

    op.create_table(
        "tax_iso_exercises",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("exercised_on", sa.Date(), nullable=False),
        sa.Column("grant", sa.String(length=64), nullable=False),
        sa.Column("shares", sa.Numeric(18, 4), nullable=False),
        sa.Column("strike", sa.Numeric(18, 6), nullable=False),
        sa.Column("fmv", sa.Numeric(18, 6), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        schema=schema,
    )
    op.create_index(
        "ix_tax_iso_exercises_user_id", "tax_iso_exercises", ["user_id"], schema=schema
    )
    op.create_index("ix_tax_iso_exercises_year", "tax_iso_exercises", ["year"], schema=schema)

    if not _sqlite():
        op.execute("GRANT ALL ON ALL TABLES IN SCHEMA tax TO CURRENT_USER")
        op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA tax GRANT ALL ON TABLES TO CURRENT_USER")


def downgrade() -> None:
    schema = _schema()
    op.drop_index("ix_tax_iso_exercises_year", table_name="tax_iso_exercises", schema=schema)
    op.drop_index("ix_tax_iso_exercises_user_id", table_name="tax_iso_exercises", schema=schema)
    op.drop_table("tax_iso_exercises", schema=schema)
    op.drop_index("ix_tax_items_year", table_name="tax_items", schema=schema)
    op.drop_index("ix_tax_items_user_id", table_name="tax_items", schema=schema)
    op.drop_table("tax_items", schema=schema)
    op.drop_index("ix_tax_documents_year", table_name="tax_documents", schema=schema)
    op.drop_index("ix_tax_documents_user_id", table_name="tax_documents", schema=schema)
    op.drop_table("tax_documents", schema=schema)
    op.drop_index("ix_tax_years_user_id", table_name="tax_years", schema=schema)
    op.drop_table("tax_years", schema=schema)
    if not _sqlite():
        op.execute("DROP SCHEMA IF EXISTS tax CASCADE")
