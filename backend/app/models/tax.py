"""Tax-year archive: forms, issues, and ISO exercises. Synthetic data only in tests."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db

TAX_YEAR_STATUSES = ("preparing", "filed", "accepted", "amended", "unknown")
TAX_DOC_STATUSES = ("expected", "available_in_portal", "received", "not_needed")
TAX_DOC_KINDS = ("form", "supporting", "filing_confirmation")
TAX_ITEM_KINDS = ("issue", "action", "question", "carryover")
TAX_ITEM_SEVERITIES = ("info", "watch", "important")
TAX_ITEM_STATUSES = ("open", "resolved")

MAX_TAX_FILE_BYTES = 25 * 1024 * 1024


class TaxYear(db.Model):
    __tablename__ = "tax_years"
    __table_args__ = (
        UniqueConstraint("user_id", "year", name="uq_tax_year_user"),
        {"schema": "tax"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="preparing")
    filing_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    states: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    filed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    accepted_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    refund_or_owed: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    refund_or_owed_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TaxDocument(db.Model):
    __tablename__ = "tax_documents"
    __table_args__ = {"schema": "tax"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    form_type: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="form")
    issuer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    account_hint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="expected")
    expected_by: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    key_amounts: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_bytes: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TaxItem(db.Model):
    __tablename__ = "tax_items"
    __table_args__ = {"schema": "tax"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TaxIsoExercise(db.Model):
    __tablename__ = "tax_iso_exercises"
    __table_args__ = {"schema": "tax"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("core.users.id"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    exercised_on: Mapped[date] = mapped_column(Date, nullable=False)
    grant: Mapped[str] = mapped_column(String(64), nullable=False)
    shares: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    strike: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    fmv: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
