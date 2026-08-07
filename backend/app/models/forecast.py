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
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class CategoryAssumption(db.Model):
    """Per-category forecast knobs: baseline, trend override, seasonality override."""

    __tablename__ = "category_assumptions"
    __table_args__ = (
        UniqueConstraint("user_id", "category_key", name="uq_forecast_category_assumption"),
        {"schema": "forecast"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    category_key: Mapped[str] = mapped_column(String(128), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    flow_type: Mapped[str] = mapped_column(String(32), nullable=False)  # spend|income|contribution|other
    # User overrides (null = use recommended from engine)
    trailing_avg_override: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    trend_annual_override: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    seasonality_override: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # {"1":1.0,...}
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class PlanInsertion(db.Model):
    """User-authored future cashflow changes (promotions, loans, rent bumps, etc.)."""

    __tablename__ = "plan_insertions"
    __table_args__ = {"schema": "forecast"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category_key: Mapped[str] = mapped_column(String(128), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    flow_type: Mapped[str] = mapped_column(String(32), nullable=False)  # spend|income|contribution|other
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    # monthly_delta = recurring change while active; one_time = single month
    amount_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="monthly_delta")
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RetirementAssumption(db.Model):
    """Forward retirement plan: contribution cadence + expected growth rate."""

    __tablename__ = "retirement_assumptions"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_forecast_retirement_assumption_user"),
        {"schema": "forecast"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    # Null contribution → use recommended (0 until we can infer)
    contribution_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    contribution_cadence: Mapped[str] = mapped_column(
        String(16), nullable=False, default="monthly"
    )  # monthly | annual
    growth_annual_override: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    fund_from_liquid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class CategoryBudget(db.Model):
    """Monthly spend budget goal per forecast category (independent of forecast overrides)."""

    __tablename__ = "category_budgets"
    __table_args__ = (
        UniqueConstraint("user_id", "category_key", name="uq_forecast_category_budget"),
        {"schema": "forecast"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    category_key: Mapped[str] = mapped_column(String(128), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
