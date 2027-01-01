"""Tax polish: document kind, unconfirmed refund/owed

Revision ID: 010_tax_polish
Revises: 009_tax_schema
Create Date: 2027-01-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "010_tax_polish"
down_revision: Union[str, None] = "009_tax_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def _schema() -> str | None:
    return None if _sqlite() else "tax"


def upgrade() -> None:
    schema = _schema()
    op.add_column(
        "tax_years",
        sa.Column(
            "refund_or_owed_confirmed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        schema=schema,
    )
    op.add_column(
        "tax_documents",
        sa.Column(
            "kind",
            sa.String(length=32),
            nullable=False,
            server_default="form",
        ),
        schema=schema,
    )


def downgrade() -> None:
    schema = _schema()
    op.drop_column("tax_documents", "kind", schema=schema)
    op.drop_column("tax_years", "refund_or_owed_confirmed", schema=schema)
