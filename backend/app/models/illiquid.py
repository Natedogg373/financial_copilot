from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

# private_equity: held lots × price_per_unit (409A/FMV)
# real_estate / other: latest total_value lump sum (home, collectibles, …)
ILLIQUID_KINDS = ("private_equity", "real_estate", "other")


class IlliquidAsset(db.Model):
    __tablename__ = "illiquid_assets"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    valuations: Mapped[list[IlliquidValuation]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )
    lots: Mapped[list[IlliquidLot]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )
    grants: Mapped[list[EquityGrant]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )


class IlliquidValuation(db.Model):
    __tablename__ = "illiquid_valuations"
    __table_args__ = (
        UniqueConstraint("asset_id", "as_of_date", name="uq_core_illiquid_valuation"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("core.users.id"), nullable=False)
    asset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("core.illiquid_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    price_per_unit: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    total_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    asset: Mapped[IlliquidAsset] = relationship(back_populates="valuations")


class IlliquidLot(db.Model):
    """Held / exercised quantity. Unexercised options are not lots."""

    __tablename__ = "illiquid_lots"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    asset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("core.illiquid_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    cost_basis: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    acquired_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    asset: Mapped[IlliquidAsset] = relationship(back_populates="lots")


class EquityGrant(db.Model):
    """Option/RSU grants for expiration tracking. Never counted in net worth."""

    __tablename__ = "equity_grants"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    asset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("core.illiquid_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    grant_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    grant_type: Mapped[str] = mapped_column(String(16), nullable=False)
    total_shares: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    vested_shares: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    vested_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    exercised_shares: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    strike_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    expiration_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    asset: Mapped[IlliquidAsset] = relationship(back_populates="grants")
