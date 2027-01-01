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
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    items: Mapped[list[PlaidItem]] = relationship(back_populates="user")


class PlaidItem(db.Model):
    __tablename__ = "plaid_items"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    plaid_item_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    institution_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    institution_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    products: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="items")
    accounts: Mapped[list[Account]] = relationship(back_populates="item")


class Account(db.Model):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("plaid_account_id", name="uq_core_plaid_account"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.plaid_items.id"), nullable=False, index=True
    )
    plaid_account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    persistent_account_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    official_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mask: Mapped[str | None] = mapped_column(String(16), nullable=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False)  # depository, credit, investment, loan
    subtype: Mapped[str | None] = mapped_column(String(64), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    current_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    available_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    keep_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    suspected_duplicate_of_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("core.accounts.id", ondelete="SET NULL"), nullable=True
    )
    raw_balances: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    item: Mapped[PlaidItem] = relationship(back_populates="accounts")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="account")
    holdings: Mapped[list[InvestmentHolding]] = relationship(back_populates="account")
    liability: Mapped[CreditLiability | None] = relationship(back_populates="account", uselist=False)


class Transaction(db.Model):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("plaid_transaction_id", name="uq_core_plaid_txn"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.accounts.id"), nullable=False, index=True
    )
    plaid_transaction_id: Mapped[str] = mapped_column(String(128), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    iso_currency_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    authorized_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    merchant_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    category: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    personal_finance_category: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    payment_channel: Mapped[str | None] = mapped_column(String(64), nullable=True)
    transaction_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    account: Mapped[Account] = relationship(back_populates="transactions")


class Security(db.Model):
    __tablename__ = "securities"
    __table_args__ = (
        UniqueConstraint("plaid_security_id", name="uq_core_plaid_security"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plaid_security_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    ticker_symbol: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    cusip: Mapped[str | None] = mapped_column(String(16), nullable=True)
    isin: Mapped[str | None] = mapped_column(String(16), nullable=True)
    type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    close_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    iso_currency_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class InvestmentHolding(db.Model):
    __tablename__ = "investment_holdings"
    __table_args__ = (
        UniqueConstraint("account_id", "security_id", name="uq_core_holding"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.accounts.id"), nullable=False, index=True
    )
    security_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.securities.id"), nullable=False, index=True
    )
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    institution_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    institution_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    cost_basis: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    iso_currency_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    account: Mapped[Account] = relationship(back_populates="holdings")
    security: Mapped[Security] = relationship()


class CreditLiability(db.Model):
    __tablename__ = "credit_liabilities"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.accounts.id"), unique=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    last_statement_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    minimum_payment_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    next_payment_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    aprs: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_overdue: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    account: Mapped[Account] = relationship(back_populates="liability")
