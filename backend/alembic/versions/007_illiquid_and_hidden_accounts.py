"""Generic illiquid assets, hidden/duplicate account flags, illiquid net worth

Revision ID: 007_illiquid_hidden
Revises: 006_reconnect_fields
Create Date: 2027-01-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "007_illiquid_hidden"
down_revision: Union[str, None] = "006_reconnect_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        schema="core",
    )
    op.add_column(
        "accounts",
        sa.Column("keep_duplicate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        schema="core",
    )
    op.add_column(
        "accounts",
        sa.Column("suspected_duplicate_of_id", sa.Integer(), nullable=True),
        schema="core",
    )
    op.create_foreign_key(
        "fk_core_accounts_suspected_dup",
        "accounts",
        "accounts",
        ["suspected_duplicate_of_id"],
        ["id"],
        source_schema="core",
        referent_schema="core",
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_core_accounts_is_hidden",
        "accounts",
        ["is_hidden"],
        schema="core",
    )

    op.add_column(
        "net_worth_snapshots",
        sa.Column(
            "illiquid_assets",
            sa.Numeric(18, 4),
            nullable=False,
            server_default="0",
        ),
        schema="mart",
    )

    op.create_table(
        "illiquid_assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
        "ix_core_illiquid_assets_user_id",
        "illiquid_assets",
        ["user_id"],
        schema="core",
    )

    op.create_table(
        "illiquid_valuations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column(
            "asset_id",
            sa.Integer(),
            sa.ForeignKey("core.illiquid_assets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        # Unit price (409A / FMV per share) OR a lump-sum mark (home value).
        sa.Column("price_per_unit", sa.Numeric(18, 6), nullable=True),
        sa.Column("total_value", sa.Numeric(18, 4), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("asset_id", "as_of_date", name="uq_core_illiquid_valuation"),
        schema="core",
    )
    op.create_index(
        "ix_core_illiquid_valuations_asset_id",
        "illiquid_valuations",
        ["asset_id"],
        schema="core",
    )

    op.create_table(
        "illiquid_lots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column(
            "asset_id",
            sa.Integer(),
            sa.ForeignKey("core.illiquid_assets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Numeric(24, 8), nullable=False),
        sa.Column("cost_basis", sa.Numeric(18, 4), nullable=True),
        sa.Column("acquired_notes", sa.Text(), nullable=True),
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
        "ix_core_illiquid_lots_user_id",
        "illiquid_lots",
        ["user_id"],
        schema="core",
    )
    op.create_index(
        "ix_core_illiquid_lots_asset_id",
        "illiquid_lots",
        ["asset_id"],
        schema="core",
    )

    # Option grants are reference/expiration tracking only — they contribute $0.
    op.create_table(
        "equity_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("core.users.id"), nullable=False),
        sa.Column(
            "asset_id",
            sa.Integer(),
            sa.ForeignKey("core.illiquid_assets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("grant_code", sa.String(length=128), nullable=True),
        sa.Column("grant_type", sa.String(length=16), nullable=False),
        sa.Column("total_shares", sa.Numeric(24, 8), nullable=True),
        sa.Column("vested_shares", sa.Numeric(24, 8), nullable=True),
        sa.Column("vested_as_of", sa.Date(), nullable=True),
        sa.Column("exercised_shares", sa.Numeric(24, 8), nullable=True),
        sa.Column("strike_price", sa.Numeric(18, 6), nullable=True),
        sa.Column("expiration_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
    op.create_index("ix_core_equity_grants_user_id", "equity_grants", ["user_id"], schema="core")
    op.create_index("ix_core_equity_grants_asset_id", "equity_grants", ["asset_id"], schema="core")


def downgrade() -> None:
    op.drop_table("equity_grants", schema="core")
    op.drop_table("illiquid_lots", schema="core")
    op.drop_table("illiquid_valuations", schema="core")
    op.drop_table("illiquid_assets", schema="core")
    op.drop_column("net_worth_snapshots", "illiquid_assets", schema="mart")
    op.drop_index("ix_core_accounts_is_hidden", table_name="accounts", schema="core")
    op.drop_constraint("fk_core_accounts_suspected_dup", "accounts", schema="core", type_="foreignkey")
    op.drop_column("accounts", "suspected_duplicate_of_id", schema="core")
    op.drop_column("accounts", "keep_duplicate", schema="core")
    op.drop_column("accounts", "is_hidden", schema="core")
