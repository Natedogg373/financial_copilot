"""Build monthly cashflow series from core transactions/accounts."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, select

from app.extensions import db
from app.models import Account, Transaction
from app.services.account_buckets import asset_bucket
from app.services.forecast.categories import (
    counts_as_depository_spend,
    is_brokerage_contribution,
    is_credit_card_payment,
    map_income_category,
    map_spend_category,
    should_exclude_income_account,
    should_exclude_spend,
)

TRANSFER_HINTS = (
    "TRANSFER",
    "TRANSFER_IN",
    "TRANSFER_OUT",
    "ACCOUNT_TRANSFER",
    "INTERNAL_ACCOUNT_TRANSFER",
)

# Mild default growth on brokerage / retirement (~6% annual)
INVESTMENT_GROWTH_MONTHLY = 0.005


def _month_start(d: date) -> date:
    return date(d.year, d.month, 1)


def _add_months(d: date, n: int) -> date:
    return d + relativedelta(months=n)


def _ym(d: date) -> str:
    return d.strftime("%Y-%m")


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


def credit_card_history_start(user_id: int) -> date | None:
    """Earliest posted transaction on any credit-card account."""
    accounts = db.session.scalars(
        select(Account).where(Account.user_id == user_id, Account.type == "credit")
    ).all()
    if not accounts:
        return None
    ids = [a.id for a in accounts]
    return db.session.scalar(
        select(func.min(Transaction.date)).where(
            Transaction.user_id == user_id,
            Transaction.account_id.in_(ids),
            Transaction.pending.is_(False),
        )
    )


def _split_window_start(card_start: date | None, history_start: date) -> date:
    """First full month used for category mix (card-era detail)."""
    if not card_start:
        return history_start
    start = _month_start(card_start)
    if card_start.day > 5:
        start = _add_months(start, 1)
    return max(start, history_start)


def _reconstruct_bucket_history(
    accounts: dict[int, Account],
    txns: list[Transaction],
    months: list[str],
    bucket: str,
) -> dict[str, float]:
    """
    Walk balances backward from today using transactions.

    Depository: undo month nets (Plaid amount>0 leaves the account).
    Brokerage/retirement with no txns: attribute checking→brokerage contributions
    into the liquid-brokerage slice; retirement stays flat when no txns exist.
    """
    # Current totals
    cash = Decimal("0")
    brokerage = Decimal("0")
    retirement = Decimal("0")
    depository_ids: set[int] = set()
    for acct in accounts.values():
        bal = acct.current_balance or Decimal("0")
        b = asset_bucket(acct)
        if b == "retirement":
            retirement += bal
        elif b == "liquid":
            if (acct.type or "").lower() == "investment":
                brokerage += bal
            else:
                cash += bal
                depository_ids.add(acct.id)

    # Net Plaid amount per month on depository liquid accounts
    dep_net: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    # Contributions from checking into brokerage (positive dollars moved)
    broker_contrib: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))

    for txn in txns:
        acct = accounts.get(txn.account_id)
        if not acct:
            continue
        ym = txn.date.strftime("%Y-%m")
        amount = txn.amount or Decimal("0")
        pfc = _pfc(txn)
        primary = str(pfc.get("primary") or "") or None
        detailed = str(pfc.get("detailed") or "") or None

        if acct.id in depository_ids:
            dep_net[ym] += amount

        if amount > 0 and is_brokerage_contribution(primary, detailed, txn):
            broker_contrib[ym] += amount

    history: dict[str, float] = {}
    # Walk from newest complete/current month backward
    for ym in reversed(months):
        if bucket == "liquid":
            history[ym] = float(cash + brokerage)
            # Undo this month to get prior month-end
            cash = cash + dep_net.get(ym, Decimal("0"))
            # Contributions increased brokerage this month — remove when going back
            brokerage = brokerage - broker_contrib.get(ym, Decimal("0"))
            if brokerage < 0:
                brokerage = Decimal("0")
        else:
            history[ym] = float(retirement)
            # No retirement txns from Plaid — flat history

    return history


def build_monthly_flows(user_id: int, history_months: int = 24) -> dict[str, Any]:
    """
    Holistic totals from depository accounts (24mo), category mix from card-era detail.

    Spend totals: checking/savings outflows including credit-card payments (which
    proxy card spend over long history). Credit-card charge lines are NOT added to
    totals (would double-count). Investment transfers (e.g. to Robinhood) are
    excluded from spend — they are net-zero within liquid.

    Category splits: itemized spend from credit cards + direct depository spend
    (rent, etc.) only in the months where card detail exists.

    Income: salary (INCOME) + other (Venmo/app paybacks); internal transfers excluded.
    """
    today = date.today()
    history_start = _month_start(_add_months(today, -(history_months - 1)))
    card_start = credit_card_history_start(user_id)
    split_start = _split_window_start(card_start, history_start)
    split_start_ym = _ym(split_start)

    accounts = {
        a.id: a
        for a in db.session.scalars(select(Account).where(Account.user_id == user_id)).all()
    }
    txns = db.session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.pending.is_(False),
            Transaction.date >= history_start,
        )
    ).all()

    by_category: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: Decimal("0")))
    meta: dict[str, dict[str, str]] = {}
    income_monthly: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    spend_monthly: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))

    for txn in txns:
        amount = txn.amount or Decimal("0")
        if amount == 0:
            continue

        acct = accounts.get(txn.account_id)
        acct_type = (acct.type if acct else "").strip().lower()
        pfc = _pfc(txn)
        primary = str(pfc.get("primary") or "") if pfc.get("primary") else None
        detailed = str(pfc.get("detailed") or "") if pfc.get("detailed") else None
        ym = txn.date.strftime("%Y-%m")

        if amount > 0:
            # Spend path — skip transfers (incl. Robinhood funding)
            if _is_transfer(txn):
                continue
            if acct_type == "credit":
                if should_exclude_spend(primary, detailed):
                    continue
                if ym < split_start_ym:
                    continue
                key, label = map_spend_category(primary, detailed, txn)
                if key == "spend:excluded_loan":
                    continue
                by_category[key][ym] += amount
                meta[key] = {"label": label, "flow_type": "spend"}
                continue

            if acct_type == "loan":
                continue

            if not counts_as_depository_spend(primary, detailed):
                continue
            spend_monthly[ym] += amount

            if ym >= split_start_ym and not is_credit_card_payment(primary, detailed):
                key, label = map_spend_category(primary, detailed, txn)
                if key == "spend:excluded_loan":
                    continue
                by_category[key][ym] += amount
                meta[key] = {"label": label, "flow_type": "spend"}
        else:
            # Income path — salary + external app inflows; not internal transfers
            if should_exclude_income_account(acct_type):
                continue
            mapped = map_income_category(primary, detailed, txn)
            if not mapped:
                continue
            key, label = mapped
            mag = abs(amount)
            by_category[key][ym] += mag
            meta[key] = {"label": label, "flow_type": "income"}
            income_monthly[ym] += mag

    months: list[str] = []
    cursor = history_start
    end_month = _month_start(today)
    while cursor <= end_month:
        months.append(_ym(cursor))
        cursor = _add_months(cursor, 1)

    split_months = [m for m in months if m >= split_start_ym]

    spend_keys = [k for k, m in meta.items() if m.get("flow_type") == "spend"]
    category_totals: dict[str, float] = {}
    for key in spend_keys:
        total = sum(float(by_category[key].get(m, 0)) for m in split_months)
        if total > 0:
            category_totals[key] = total
    mix_sum = sum(category_totals.values()) or 1.0
    split_pct = {k: v / mix_sum for k, v in category_totals.items()}

    liquid = Decimal("0")
    retirement = Decimal("0")
    brokerage_liquid = Decimal("0")
    for acct in accounts.values():
        bal = acct.current_balance or Decimal("0")
        bucket = asset_bucket(acct)
        if bucket == "retirement":
            retirement += bal
        elif bucket == "liquid":
            liquid += bal
            if (acct.type or "").lower() == "investment":
                brokerage_liquid += bal

    liquid_history = _reconstruct_bucket_history(accounts, txns, months, "liquid")
    retirement_history = _reconstruct_bucket_history(accounts, txns, months, "retirement")

    return {
        "months": months,
        "split_months": split_months,
        "by_category": {k: dict(v) for k, v in by_category.items()},
        "meta": meta,
        "income_monthly": dict(income_monthly),
        "spend_monthly": dict(spend_monthly),
        "split_pct": split_pct,
        "liquid_monthly": liquid_history,
        "retirement_monthly": retirement_history,
        "starting_liquid": liquid,
        "starting_retirement": retirement,
        "starting_brokerage_liquid": brokerage_liquid,
        "as_of": today.isoformat(),
        "coverage_start": _ym(history_start),
        "split_start": split_start_ym,
        "credit_card_history_start": card_start.isoformat() if card_start else None,
        "method": "depository_total_x_card_splits",
    }
