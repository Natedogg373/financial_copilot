from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class MerchantCategoryRule(db.Model):
    """Per-user merchant pattern → spend category. Sync never touches these."""

    __tablename__ = "merchant_category_rules"
    __table_args__ = (
        UniqueConstraint("user_id", "pattern", "match_type", name="uq_core_merchant_category_rule"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    pattern: Mapped[str] = mapped_column(String(255), nullable=False)
    match_type: Mapped[str] = mapped_column(String(16), nullable=False)  # exact | contains
    category_key: Mapped[str] = mapped_column(String(128), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TransactionCategoryOverride(db.Model):
    """User recategorize of one txn. Not a Plaid field — ingest must not wipe it."""

    __tablename__ = "transaction_category_overrides"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    transaction_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("core.transactions.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    plaid_transaction_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True
    )
    account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    txn_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    name_normalized: Mapped[str | None] = mapped_column(String(512), nullable=True)
    category_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
