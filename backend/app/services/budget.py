"""Monthly spend budget tracker: category + vendor actuals with goal defaults."""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from dateutil.relativedelta import relativedelta
from sqlalchemy import select

from app.extensions import db
from app.models import Account, CategoryBudget, Transaction
from app.services.forecast.categories import (
    counts_as_depository_spend,
    is_credit_card_payment,
    map_spend_category,
    should_exclude_spend,
)
from app.services.forecast.compose import build_assumptions_view

MAX_VENDORS = 6
MIN_VENDOR_SHARE = 0.03  # collapse tiny slices into Other

TRANSFER_HINTS = (
    "TRANSFER",
    "TRANSFER_IN",
    "TRANSFER_OUT",
    "ACCOUNT_TRANSFER",
    "INTERNAL_ACCOUNT_TRANSFER",
)


def _pfc(txn: Transaction) -> dict:
    return txn.personal_finance_category if isinstance(txn.personal_finance_category, dict) else {}


def _is_transfer(txn: Transaction) -> bool:
    """Internal / investment transfers — excluded from spend totals."""
    pfc = _pfc(txn)
    primary = str(pfc.get("primary") or "").upper()
    detailed = str(pfc.get("detailed") or "").upper()
    if any(h in primary or h in detailed for h in TRANSFER_HINTS):
        return True
    if primary in {"TRANSFER_IN", "TRANSFER_OUT"}:
        return True
    name = (txn.name or "").lower()
    if "transfer" in name and "keep the change" not in name:
        return True
    return False


def _parse_year_month(year_month: str | None) -> date:
    """Return first day of the requested (or current) month."""
    if year_month:
        try:
            y, m = year_month.split("-", 1)
            return date(int(y), int(m), 1)
        except (TypeError, ValueError):
            pass
    today = date.today()
    return date(today.year, today.month, 1)


def _vendor_name(txn: Transaction) -> str:
    raw = (txn.merchant_name or txn.name or "Unknown").strip()
    if not raw:
        return "Unknown"
    cleaned = " ".join(raw.split())
    return cleaned[:80]


def _collapse_vendors(
    vendor_totals: dict[str, Decimal],
) -> list[dict[str, Any]]:
    """Keep top vendors; fold the rest into Other."""
    items = sorted(vendor_totals.items(), key=lambda kv: float(kv[1]), reverse=True)
    total = sum((v for _, v in items), Decimal("0"))
    if total <= 0:
        return []

    kept: list[tuple[str, Decimal]] = []
    other = Decimal("0")
    for i, (name, amount) in enumerate(items):
        share = float(amount / total) if total else 0.0
        if i < MAX_VENDORS and share >= MIN_VENDOR_SHARE:
            kept.append((name, amount))
        else:
            other += amount

    if other > 0:
        merged = False
        for i, (name, amount) in enumerate(kept):
            if name.lower() == "other":
                kept[i] = (name, amount + other)
                merged = True
                break
        if not merged:
            kept.append(("Other", other))

    return [
        {"name": name, "amount": round(float(amount), 2)}
        for name, amount in kept
        if amount > 0
    ]


def _month_spend_by_category_vendor(
    user_id: int, month_start: date
) -> dict[str, dict[str, Any]]:
    """
    Itemized spend for one calendar month, keyed by forecast spend category.

    Same inclusion rules as forecast category mix: credit-card charges +
    direct depository spend (not CC payments / transfers / loans).
    """
    last_day = monthrange(month_start.year, month_start.month)[1]
    month_end = date(month_start.year, month_start.month, last_day)

    accounts = {
        a.id: a
        for a in db.session.scalars(select(Account).where(Account.user_id == user_id)).all()
    }
    txns = db.session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.pending.is_(False),
            Transaction.date >= month_start,
            Transaction.date <= month_end,
        )
    ).all()

    buckets: dict[str, dict[str, Any]] = {}

    for txn in txns:
        amount = txn.amount or Decimal("0")
        if amount <= 0:
            continue

        acct = accounts.get(txn.account_id)
        acct_type = (acct.type if acct else "").strip().lower()
        pfc = _pfc(txn)
        primary = str(pfc.get("primary") or "") if pfc.get("primary") else None
        detailed = str(pfc.get("detailed") or "") if pfc.get("detailed") else None

        if _is_transfer(txn):
            continue

        include = False
        if acct_type == "credit":
            if should_exclude_spend(primary, detailed):
                continue
            include = True
        elif acct_type == "loan":
            continue
        elif counts_as_depository_spend(primary, detailed) and not is_credit_card_payment(
            primary, detailed
        ):
            include = True

        if not include:
            continue

        key, label = map_spend_category(primary, detailed, txn)
        if key == "spend:excluded_loan":
            continue

        bucket = buckets.get(key)
        if not bucket:
            bucket = {
                "label": label,
                "vendors": defaultdict(lambda: Decimal("0")),
                "spent": Decimal("0"),
            }
            buckets[key] = bucket

        vendor = _vendor_name(txn)
        bucket["vendors"][vendor] += amount
        bucket["spent"] += amount

    return buckets


def build_monthly_budget(user_id: int, year_month: str | None = None) -> dict[str, Any]:
    month_start = _parse_year_month(year_month)
    ym = month_start.strftime("%Y-%m")
    today = date.today()
    is_current = month_start.year == today.year and month_start.month == today.month

    spend = _month_spend_by_category_vendor(user_id, month_start)

    assumptions = {
        row["category_key"]: row
        for row in build_assumptions_view(user_id)
        if row.get("flow_type") == "spend" and row.get("enabled", True)
    }

    saved = {
        b.category_key: b
        for b in CategoryBudget.query.filter_by(user_id=user_id).all()
    }

    keys = set(spend.keys()) | set(assumptions.keys()) | set(saved.keys())
    categories: list[dict[str, Any]] = []

    for key in keys:
        if key.startswith("channel:") or key == "spend:excluded_loan":
            continue

        assump = assumptions.get(key)
        spent_bucket = spend.get(key)
        label = (
            (assump or {}).get("label")
            or (spent_bucket or {}).get("label")
            or key.replace("spend:", "").replace("_", " ").title()
        )
        goal_default = float((assump or {}).get("trailing_avg") or 0.0)
        custom = saved.get(key)
        if custom is not None:
            goal = float(custom.amount)
            goal_is_custom = True
        else:
            goal = goal_default
            goal_is_custom = False

        spent = float(spent_bucket["spent"]) if spent_bucket else 0.0
        vendors = _collapse_vendors(spent_bucket["vendors"]) if spent_bucket else []

        if spent < 0.01 and goal_default < 1.0 and not goal_is_custom:
            continue

        categories.append(
            {
                "category_key": key,
                "label": label,
                "spent": round(spent, 2),
                "goal": round(goal, 2),
                "goal_default": round(goal_default, 2),
                "goal_is_custom": goal_is_custom,
                "remaining": round(goal - spent, 2),
                "over_budget": spent > goal + 0.005 if goal > 0 else False,
                "vendors": vendors,
            }
        )

    categories.sort(key=lambda c: (-c["spent"], c["label"].lower()))

    prev_month = month_start - relativedelta(months=1)
    next_month = month_start + relativedelta(months=1)
    next_ym = None if is_current else next_month.strftime("%Y-%m")

    return {
        "year_month": ym,
        "is_current_month": is_current,
        "prev_year_month": prev_month.strftime("%Y-%m"),
        "next_year_month": next_ym,
        "categories": categories,
        "total_spent": round(sum(c["spent"] for c in categories), 2),
        "total_goal": round(sum(c["goal"] for c in categories), 2),
        "as_of": today.isoformat(),
    }


def upsert_budget_goal(
    user_id: int, category_key: str, amount: float | None
) -> CategoryBudget | None:
    """
    Set a custom monthly budget amount, or clear it (amount=None) to revert
    to the forecast trailing average default.
    """
    row = CategoryBudget.query.filter_by(
        user_id=user_id, category_key=category_key
    ).one_or_none()

    if amount is None:
        if row:
            db.session.delete(row)
            db.session.commit()
        return None

    if amount < 0:
        raise ValueError("amount must be >= 0")

    if row is None:
        row = CategoryBudget(
            user_id=user_id, category_key=category_key, amount=Decimal(str(amount))
        )
        db.session.add(row)
    else:
        row.amount = Decimal(str(amount))
    db.session.commit()
    return row
