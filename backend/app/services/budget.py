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
from app.models.categorize import MerchantCategoryRule, TransactionCategoryOverride
from app.services.classify import (
    SPEND_CATEGORIES,
    ClassifyContext,
    attach_override_to_transaction,
    category_label,
    load_classify_context,
    normalize_text,
)
from app.services.forecast.compose import build_assumptions_view
from app.services.mart_refresh import refresh_marts_for_user

MAX_VENDORS = 6
MIN_VENDOR_SHARE = 0.03
MAX_TXNS_PER_CATEGORY = 40


def _parse_year_month(year_month: str | None) -> date:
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
    return " ".join(raw.split())[:80]


def _collapse_vendors(vendor_totals: dict[str, Decimal]) -> list[dict[str, Any]]:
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


def _month_range(month_start: date) -> tuple[date, date]:
    last_day = monthrange(month_start.year, month_start.month)[1]
    return month_start, date(month_start.year, month_start.month, last_day)


def classified_month_spend(
    user_id: int, month_start: date, ctx: ClassifyContext | None = None
) -> dict[str, dict[str, Any]]:
    """Itemized spend for one month. Each included txn is in exactly one category."""
    ctx = ctx or load_classify_context(user_id)
    _start, month_end = _month_range(month_start)
    accounts = {
        a.id: a
        for a in db.session.scalars(select(Account).where(Account.user_id == user_id)).all()
    }
    txns = db.session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.date >= month_start,
            Transaction.date <= month_end,
        )
    ).all()

    buckets: dict[str, dict[str, Any]] = {}
    for txn in txns:
        acct = accounts.get(txn.account_id)
        outcome = ctx.classify(txn, acct)
        if not outcome.included or not outcome.category_key:
            continue
        amount = txn.amount or Decimal("0")
        bucket = buckets.get(outcome.category_key)
        if not bucket:
            bucket = {
                "label": outcome.label or category_label(outcome.category_key),
                "vendors": defaultdict(lambda: Decimal("0")),
                "spent": Decimal("0"),
                "transactions": [],
            }
            buckets[outcome.category_key] = bucket
        vendor = _vendor_name(txn)
        bucket["vendors"][vendor] += amount
        bucket["spent"] += amount
        bucket["transactions"].append(
            {
                "id": txn.id,
                "date": txn.date.isoformat(),
                "name": txn.name,
                "merchant_name": txn.merchant_name,
                "amount": round(float(amount), 2),
                "account_id": txn.account_id,
                "reason": outcome.reason,
                "category_key": outcome.category_key,
            }
        )
    for bucket in buckets.values():
        bucket["transactions"].sort(key=lambda row: (row["date"], row["id"]), reverse=True)
        bucket["transaction_count"] = len(bucket["transactions"])
        bucket["transactions"] = bucket["transactions"][:MAX_TXNS_PER_CATEGORY]
    return buckets


def build_monthly_budget(user_id: int, year_month: str | None = None) -> dict[str, Any]:
    month_start = _parse_year_month(year_month)
    ym = month_start.strftime("%Y-%m")
    today = date.today()
    is_current = month_start.year == today.year and month_start.month == today.month
    ctx = load_classify_context(user_id)
    spend = classified_month_spend(user_id, month_start, ctx)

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
        if key.startswith("channel:") or not key.startswith("spend:"):
            continue
        assump = assumptions.get(key)
        spent_bucket = spend.get(key)
        label = (
            (assump or {}).get("label")
            or (spent_bucket or {}).get("label")
            or category_label(key)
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
        txns = spent_bucket["transactions"] if spent_bucket else []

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
                "transactions": txns,
                "transaction_count": spent_bucket["transaction_count"] if spent_bucket else 0,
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
        "spend_categories": [
            {"key": key, "label": label} for key, label in SPEND_CATEGORIES.items()
        ],
    }


def upsert_budget_goal(
    user_id: int, category_key: str, amount: float | None
) -> CategoryBudget | None:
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


def recategorize_transaction(
    user_id: int,
    transaction_id: int,
    category_key: str,
    apply_to: str = "transaction",
) -> dict[str, Any]:
    if category_key not in SPEND_CATEGORIES:
        raise ValueError("Unknown category_key")
    txn = Transaction.query.filter_by(id=transaction_id, user_id=user_id).first()
    if not txn:
        raise ValueError("Transaction not found")

    apply_to = (apply_to or "transaction").strip().lower()
    if apply_to == "merchant":
        pattern = normalize_text(txn.merchant_name or txn.name)
        if not pattern:
            raise ValueError("No merchant name to apply a rule to")
        existing = MerchantCategoryRule.query.filter_by(
            user_id=user_id, pattern=pattern, match_type="exact"
        ).first()
        if existing:
            existing.category_key = category_key
            existing.enabled = True
            existing.priority = max(int(existing.priority or 100), 400)
        else:
            db.session.add(
                MerchantCategoryRule(
                    user_id=user_id,
                    pattern=pattern,
                    match_type="exact",
                    category_key=category_key,
                    priority=400,
                    enabled=True,
                    is_default=False,
                )
            )
        db.session.commit()
    else:
        row = TransactionCategoryOverride.query.filter_by(transaction_id=txn.id).first()
        if row is None:
            row = TransactionCategoryOverride.query.filter_by(
                user_id=user_id, plaid_transaction_id=txn.plaid_transaction_id
            ).first()
        if row is None:
            row = TransactionCategoryOverride(user_id=user_id)
            db.session.add(row)
        row.category_key = category_key
        row.transaction_id = txn.id
        row.plaid_transaction_id = txn.plaid_transaction_id
        row.account_id = txn.account_id
        row.amount = txn.amount
        row.txn_date = txn.date
        row.name_normalized = normalize_text(txn.merchant_name or txn.name)
        db.session.commit()
        attach_override_to_transaction(txn)
        db.session.commit()

    try:
        refresh_marts_for_user(user_id)
    except Exception:
        db.session.rollback()

    return {"ok": True, "category_key": category_key, "apply_to": apply_to}
