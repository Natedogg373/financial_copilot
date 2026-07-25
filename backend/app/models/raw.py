from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class RawPayload(db.Model):
    __tablename__ = "payloads"
    __table_args__ = {"schema": "raw"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    plaid_item_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)  # accounts, transactions, holdings, ...
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SyncCursor(db.Model):
    __tablename__ = "sync_cursors"
    __table_args__ = (
        UniqueConstraint("plaid_item_id", "cursor_type", name="uq_raw_sync_cursor"),
        {"schema": "raw"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plaid_item_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    cursor_type: Mapped[str] = mapped_column(String(64), nullable=False)  # transactions
    cursor_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
