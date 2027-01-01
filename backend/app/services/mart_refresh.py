"""Rebuild mart.* tables from core for faster analysis reads."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.extensions import db
from app.models import (
    Account,
    AccountBalanceDaily,
    CashflowMonthly,
    NetWorthSnapshot,
    SpendingByCategoryMonthly,
    Transaction,
)
from app.services.account_buckets import (
    asset_bucket,
    is_counted,
    is_hidden_or_unconfirmed_duplicate,
)
from app.services.illiquid import illiquid_total_for_user


def refresh_marts_for_user(user_id: int) -> dict:
    session: Session = db.session
    today = date.today()

    balances = _refresh_balances(session, user_id, today)
    spending = _refresh_spending(session, user_id)
    net_worth = _refresh_net_worth(session, user_id, today)
    cashflow = _refresh_cashflow(session, user_id)
    session.commit()

    return {
        "balances_rows": balances,
        "spending_rows": spending,
        "net_worth": float(net_worth),
        "cashflow_rows": cashflow,
    }


def _refresh_balances(session: Session, user_id: int, as_of: date) -> int:
    session.execute(
        delete(AccountBalanceDaily).where(
            AccountBalanceDaily.user_id == user_id,
            AccountBalanceDaily.as_of_date == as_of,
        )
    )
    accounts = session.scalars(
        select(Account).where(Account.user_id == user_id, Account.is_active.is_(True))
    ).all()
    counted = [acct for acct in accounts if is_counted(acct)]
    for acct in counted:
        session.add(
            AccountBalanceDaily(
                user_id=user_id,
                account_id=acct.id,
                as_of_date=as_of,
                account_type=acct.type,
                current_balance=acct.current_balance,
                available_balance=acct.available_balance,
                currency=acct.currency or "USD",
            )
        )
    return len(counted)


def _analysis_accounts(session: Session, user_id: int) -> dict[int, Account]:
    accounts = session.scalars(select(Account).where(Account.user_id == user_id)).all()
    return {acct.id: acct for acct in accounts}


def _refresh_spending(session: Session, user_id: int) -> int:
    """Itemized spend using the shared classifier (not gross cash flow)."""
    from app.services.classify import load_classify_context

    session.execute(
        delete(SpendingByCategoryMonthly).where(SpendingByCategoryMonthly.user_id == user_id)
    )
    ctx = load_classify_context(user_id)
    accounts = _analysis_accounts(session, user_id)
    txns = session.scalars(select(Transaction).where(Transaction.user_id == user_id)).all()

    buckets: dict[tuple, dict] = {}
    for txn in txns:
        outcome = ctx.classify(txn, accounts.get(txn.account_id))
        if not outcome.included:
            continue
        ym = txn.date.strftime("%Y-%m")
        cat = outcome.label or outcome.category_key or "General"
        key = (user_id, ym, cat, txn.account_id)
        if key not in buckets:
            buckets[key] = {"amount": Decimal("0"), "count": 0}
        buckets[key]["amount"] += txn.amount or Decimal("0")
        buckets[key]["count"] += 1

    for (uid, ym, cat, acct_id), vals in buckets.items():
        session.add(
            SpendingByCategoryMonthly(
                user_id=uid,
                account_id=acct_id,
                year_month=ym,
                category=cat,
                amount=vals["amount"],
                txn_count=vals["count"],
            )
        )
    return len(buckets)


def _refresh_net_worth(session: Session, user_id: int, as_of: date) -> Decimal:
    session.execute(
        delete(NetWorthSnapshot).where(
            NetWorthSnapshot.user_id == user_id,
            NetWorthSnapshot.as_of_date == as_of,
        )
    )
    accounts = session.scalars(
        select(Account).where(Account.user_id == user_id, Account.is_active.is_(True))
    ).all()
    liquid = Decimal("0")
    retirement = Decimal("0")
    liabilities = Decimal("0")
    for acct in accounts:
        if not is_counted(acct):
            continue
        bal = acct.current_balance or Decimal("0")
        bucket = asset_bucket(acct)
        if bucket == "liability":
            liabilities += abs(bal)
        elif bucket == "retirement":
            retirement += bal
        else:
            liquid += bal

    illiquid = illiquid_total_for_user(user_id, as_of)
    assets = liquid + retirement + illiquid
    net = assets - liabilities
    session.add(
        NetWorthSnapshot(
            user_id=user_id,
            as_of_date=as_of,
            assets=assets,
            liquid_assets=liquid,
            retirement_assets=retirement,
            illiquid_assets=illiquid,
            liabilities=liabilities,
            net_worth=net,
        )
    )
    return net


def _refresh_cashflow(session: Session, user_id: int) -> int:
    """Gross cash flow: posted inflows/outflows on non-hidden accounts, including transfers.

    Itemized spend lives in spending_by_category_monthly (classifier). This series is
    labeled gross so card payments and transfers still show up in cash movement.
    """
    session.execute(delete(CashflowMonthly).where(CashflowMonthly.user_id == user_id))
    accounts = _analysis_accounts(session, user_id)
    txns = session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.pending.is_(False),
        )
    ).all()

    buckets: dict[str, dict[str, Decimal]] = {}
    for txn in txns:
        if is_hidden_or_unconfirmed_duplicate(accounts.get(txn.account_id)):
            continue
        ym = txn.date.strftime("%Y-%m")
        if ym not in buckets:
            buckets[ym] = {"inflow": Decimal("0"), "outflow": Decimal("0")}
        amount = txn.amount or Decimal("0")
        if amount < 0:
            buckets[ym]["inflow"] += -amount
        elif amount > 0:
            buckets[ym]["outflow"] += amount

    for ym, vals in buckets.items():
        session.add(
            CashflowMonthly(
                user_id=user_id,
                year_month=ym,
                inflow=vals["inflow"],
                outflow=vals["outflow"],
                net=vals["inflow"] - vals["outflow"],
            )
        )
    return len(buckets)
