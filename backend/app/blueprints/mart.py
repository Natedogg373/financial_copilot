from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.models import (
    AccountBalanceDaily,
    CashflowMonthly,
    NetWorthSnapshot,
    SpendingByCategoryMonthly,
)
from app.services.bootstrap import current_user_id

bp = Blueprint("mart", __name__)


def _num(v):
    return float(v) if v is not None else None


@bp.get("/net-worth")
def net_worth():
    user_id = current_user_id()
    rows = (
        NetWorthSnapshot.query.filter_by(user_id=user_id)
        .order_by(NetWorthSnapshot.as_of_date.desc())
        .limit(90)
        .all()
    )
    latest = rows[0] if rows else None
    return jsonify(
        {
            "latest": {
                "as_of_date": latest.as_of_date.isoformat(),
                "assets": _num(latest.assets),
                "liquid_assets": _num(latest.liquid_assets),
                "retirement_assets": _num(latest.retirement_assets),
                "illiquid_assets": _num(getattr(latest, "illiquid_assets", 0) or 0),
                "liabilities": _num(latest.liabilities),
                "net_worth": _num(latest.net_worth),
            }
            if latest
            else None,
            "history": [
                {
                    "as_of_date": r.as_of_date.isoformat(),
                    "assets": _num(r.assets),
                    "liquid_assets": _num(r.liquid_assets),
                    "retirement_assets": _num(r.retirement_assets),
                    "illiquid_assets": _num(getattr(r, "illiquid_assets", 0) or 0),
                    "liabilities": _num(r.liabilities),
                    "net_worth": _num(r.net_worth),
                }
                for r in reversed(rows)
            ],
        }
    )


@bp.get("/spending")
def spending():
    user_id = current_user_id()
    year_month = request.args.get("year_month")
    q = SpendingByCategoryMonthly.query.filter_by(user_id=user_id)
    if year_month:
        q = q.filter_by(year_month=year_month)
    rows = q.order_by(SpendingByCategoryMonthly.year_month.desc()).all()

    # Aggregate across accounts by category + month
    aggregated: dict[tuple[str, str], dict] = {}
    for r in rows:
        key = (r.year_month, r.category)
        if key not in aggregated:
            aggregated[key] = {"amount": 0.0, "txn_count": 0}
        aggregated[key]["amount"] += float(r.amount or 0)
        aggregated[key]["txn_count"] += int(r.txn_count or 0)

    return jsonify(
        {
            "kind": "classified_spend",
            "spending": [
                {
                    "year_month": ym,
                    "category": cat,
                    "amount": vals["amount"],
                    "txn_count": vals["txn_count"],
                }
                for (ym, cat), vals in sorted(
                    aggregated.items(), key=lambda x: (x[0][0], -x[1]["amount"]), reverse=True
                )
            ],
        }
    )


@bp.get("/cashflow")
def cashflow():
    user_id = current_user_id()
    rows = (
        CashflowMonthly.query.filter_by(user_id=user_id)
        .order_by(CashflowMonthly.year_month.desc())
        .limit(36)
        .all()
    )
    return jsonify(
        {
            "kind": "gross_cash_flow",
            "note": (
                "Gross inflows/outflows including transfers and card payments. "
                "Itemized spend is GET /api/mart/spending."
            ),
            "cashflow": [
                {
                    "year_month": r.year_month,
                    "inflow": _num(r.inflow),
                    "outflow": _num(r.outflow),
                    "net": _num(r.net),
                }
                for r in rows
            ],
        }
    )


@bp.get("/balances")
def balances():
    user_id = current_user_id()
    as_of = request.args.get("as_of")
    q = AccountBalanceDaily.query.filter_by(user_id=user_id)
    if as_of:
        q = q.filter_by(as_of_date=as_of)
    else:
        latest = (
            AccountBalanceDaily.query.filter_by(user_id=user_id)
            .order_by(AccountBalanceDaily.as_of_date.desc())
            .first()
        )
        if latest:
            q = q.filter_by(as_of_date=latest.as_of_date)
    rows = q.all()
    return jsonify(
        {
            "balances": [
                {
                    "account_id": r.account_id,
                    "as_of_date": r.as_of_date.isoformat(),
                    "account_type": r.account_type,
                    "current_balance": _num(r.current_balance),
                    "available_balance": _num(r.available_balance),
                    "currency": r.currency,
                }
                for r in rows
            ]
        }
    )
