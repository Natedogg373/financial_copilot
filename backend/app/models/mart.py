from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class AccountBalanceDaily(db.Model):
    __tablename__ = "account_balances_daily"
    __table_args__ = (
        UniqueConstraint("account_id", "as_of_date", name="uq_mart_balance_daily"),
        {"schema": "mart"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    account_type: Mapped[str] = mapped_column(String(64), nullable=False)
    current_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    available_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")


class SpendingByCategoryMonthly(db.Model):
    __tablename__ = "spending_by_category_monthly"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "year_month", "category", "account_id", name="uq_mart_spend_cat"
        ),
        {"schema": "mart"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # YYYY-MM
    category: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    txn_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class NetWorthSnapshot(db.Model):
    __tablename__ = "net_worth_snapshots"
    __table_args__ = (
        UniqueConstraint("user_id", "as_of_date", name="uq_mart_net_worth"),
        {"schema": "mart"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    assets: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    liquid_assets: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    retirement_assets: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    illiquid_assets: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    liabilities: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    net_worth: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CashflowMonthly(db.Model):
    __tablename__ = "cashflow_monthly"
    __table_args__ = (
        UniqueConstraint("user_id", "year_month", name="uq_mart_cashflow"),
        {"schema": "mart"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    year_month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    inflow: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    outflow: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    net: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=0)
