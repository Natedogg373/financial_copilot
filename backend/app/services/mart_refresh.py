"""Rebuild mart.* tables from core for faster analysis reads."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import case, delete, func, select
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
from app.services.account_buckets import asset_bucket


ASSET_TYPES = {"depository", "investment", "brokerage", "other"}
LIABILITY_TYPES = {"credit", "loan"}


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
    for acct in accounts:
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
    return len(accounts)


def _category_label(txn: Transaction) -> str:
    pfc = txn.personal_finance_category or {}
    if isinstance(pfc, dict):
        primary = pfc.get("primary") or pfc.get("detailed")
        if primary:
            return str(primary)
    if txn.category and isinstance(txn.category, list) and txn.category:
        return str(txn.category[0])
    return "Uncategorized"


def _refresh_spending(session: Session, user_id: int) -> int:
    session.execute(
        delete(SpendingByCategoryMonthly).where(SpendingByCategoryMonthly.user_id == user_id)
    )
    txns = session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.pending.is_(False),
            Transaction.amount > 0,  # Plaid: positive = money out
        )
    ).all()

    buckets: dict[tuple, dict] = {}
    for txn in txns:
        ym = txn.date.strftime("%Y-%m")
        cat = _category_label(txn)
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
        bal = acct.current_balance or Decimal("0")
        bucket = asset_bucket(acct)
        if bucket == "liability":
            liabilities += abs(bal)
        elif bucket == "retirement":
            retirement += bal
        else:
            liquid += bal

    assets = liquid + retirement
    net = assets - liabilities
    session.add(
        NetWorthSnapshot(
            user_id=user_id,
            as_of_date=as_of,
            assets=assets,
            liquid_assets=liquid,
            retirement_assets=retirement,
            liabilities=liabilities,
            net_worth=net,
        )
    )
    return net


def _refresh_cashflow(session: Session, user_id: int) -> int:
    session.execute(delete(CashflowMonthly).where(CashflowMonthly.user_id == user_id))

    year_month = func.to_char(Transaction.date, "YYYY-MM")
    inflow = func.coalesce(
        func.sum(case((Transaction.amount < 0, -Transaction.amount), else_=0)),
        0,
    )
    outflow = func.coalesce(
        func.sum(case((Transaction.amount > 0, Transaction.amount), else_=0)),
        0,
    )

    rows = session.execute(
        select(
            year_month.label("ym"),
            inflow.label("inflow"),
            outflow.label("outflow"),
        )
        .where(Transaction.user_id == user_id, Transaction.pending.is_(False))
        .group_by(year_month)
    ).all()

    for row in rows:
        inf = Decimal(str(row.inflow or 0))
        out = Decimal(str(row.outflow or 0))
        session.add(
            CashflowMonthly(
                user_id=user_id,
                year_month=str(row.ym),
                inflow=inf,
                outflow=out,
                net=inf - out,
            )
        )
    return len(rows)
