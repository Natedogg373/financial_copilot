"""Grant tax schema DML to fc_bot (no CREATE)

Revision ID: 011_fc_bot_tax_grants
Revises: 010_tax_polish
Create Date: 2027-01-01
"""

from typing import Sequence, Union

from app.alembic_helpers import grant_fc_bot, revoke_fc_bot

revision: str = "011_fc_bot_tax_grants"
down_revision: Union[str, None] = "010_tax_polish"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    grant_fc_bot("tax")


def downgrade() -> None:
    revoke_fc_bot("tax")
