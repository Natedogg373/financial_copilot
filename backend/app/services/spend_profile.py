"""Build average monthly spend by card-optimizer category from Plaid txns."""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal

from app.models import Account, Transaction
from app.services.account_buckets import is_counted
from app.services.card_spend_categories import (
    EVERYTHING_ELSE_ID,
    RENT_ID,
    map_card_spend_category,
    should_count_for_card_spend,
)


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _shift_month(d: date, delta: int) -> date:
    """Shift by delta months, clamping to day 1 of the resulting month."""
    y = d.year
    m = d.month + delta
    while m < 1:
        m += 12
        y -= 1
    while m > 12:
        m -= 12
        y += 1
    return date(y, m, 1)


def _complete_months(n: int, as_of: date | None = None) -> list[str]:
    """Last N fully completed calendar months (excludes current partial month)."""
    today = as_of or date.today()
    first_of_this = today.replace(day=1)
    months: list[str] = []
    cursor = _shift_month(first_of_this, -1)
    for _ in range(n):
        months.append(_month_key(cursor))
        cursor = _shift_month(cursor, -1)
    months.reverse()
    return months


def build_spend_profile(user_id: int, months: int = 3) -> dict:
    months = max(1, min(int(months), 24))
    month_keys = _complete_months(months)
    if not month_keys:
        return {
            "months_used": [],
            "monthly_avg": {},
            "category_ids": [],
            "rent_monthly_avg": 0.0,
            "source": "plaid",
        }

    start = date.fromisoformat(f"{month_keys[0]}-01")
    end_month = date.fromisoformat(f"{month_keys[-1]}-01")
    end = date(end_month.year, end_month.month, monthrange(end_month.year, end_month.month)[1])

    accounts = {
        a.id: a
        for a in Account.query.filter_by(user_id=user_id, is_active=True).all()
        if is_counted(a)
    }

    txns = (
        Transaction.query.filter(
            Transaction.user_id == user_id,
            Transaction.date >= start,
            Transaction.date <= end,
            Transaction.pending.is_(False),
        )
        .all()
    )

    # category -> month -> sum
    by_cat_month: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(lambda: Decimal("0"))
    )

    for txn in txns:
        acct = accounts.get(txn.account_id)
        if not acct:
            continue
        acct_type = acct.type
        if not should_count_for_card_spend(txn, acct_type):
            continue
        cat = map_card_spend_category(txn)
        ym = _month_key(txn.date)
        if ym not in month_keys:
            continue
        by_cat_month[cat][ym] += Decimal(str(txn.amount or 0))

    n = Decimal(len(month_keys))
    monthly_avg: dict[str, float] = {}
    rent_monthly_avg = 0.0
    for cat, month_map in by_cat_month.items():
        total = sum(month_map.values(), Decimal("0"))
        avg = float(total / n)
        if avg < 1.0:  # ignore noise under $1/mo
            continue
        if cat == RENT_ID:
            rent_monthly_avg = round(avg, 2)
            continue
        monthly_avg[cat] = round(avg, 2)

    # Prefer split travel over coarse travel when both present
    if "travel" in monthly_avg and any(
        k in monthly_avg for k in ("airfare", "hotels", "rental_cars")
    ):
        # Move coarse travel remainder into all_other rather than double-count
        monthly_avg[EVERYTHING_ELSE_ID] = round(
            monthly_avg.get(EVERYTHING_ELSE_ID, 0.0) + monthly_avg.pop("travel"),
            2,
        )

    # Prefer online split over all-in-one
    if "online_shopping" in monthly_avg and any(
        k in monthly_avg for k in ("online_shopping_other", "amazon_prime")
    ):
        monthly_avg[EVERYTHING_ELSE_ID] = round(
            monthly_avg.get(EVERYTHING_ELSE_ID, 0.0)
            + monthly_avg.pop("online_shopping"),
            2,
        )

    category_ids = sorted(
        k for k in monthly_avg.keys() if k != EVERYTHING_ELSE_ID and monthly_avg[k] > 0
    )

    # Ensure all_other key exists when there is any spend
    if monthly_avg and EVERYTHING_ELSE_ID not in monthly_avg:
        monthly_avg[EVERYTHING_ELSE_ID] = 0.0

    return {
        "months_used": month_keys,
        "monthly_avg": monthly_avg,
        "category_ids": category_ids,
        "rent_monthly_avg": rent_monthly_avg,
        "source": "plaid",
    }
