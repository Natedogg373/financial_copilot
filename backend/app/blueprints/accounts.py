from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models import Account, InvestmentHolding, PlaidItem, Security, Transaction
from app.services.account_buckets import home_section, is_counted, is_suspected_duplicate
from app.services.bootstrap import current_user_id
from app.services.duplicates import duplicate_payload
from app.services.mart_refresh import refresh_marts_for_user

bp = Blueprint("accounts", __name__)


def _num(v):
    return float(v) if v is not None else None


def _account_json(account: Account, items: dict, accounts_by_id: dict) -> dict:
    item = items.get(account.item_id)
    return {
        "id": account.id,
        "name": account.name,
        "official_name": account.official_name,
        "mask": account.mask,
        "type": account.type,
        "subtype": account.subtype,
        "currency": account.currency,
        "current_balance": _num(account.current_balance),
        "available_balance": _num(account.available_balance),
        "credit_limit": _num(account.credit_limit),
        "institution_name": item.institution_name if item else None,
        "item_id": account.item_id,
        "updated_at": account.updated_at.isoformat() if account.updated_at else None,
        "is_hidden": bool(account.is_hidden),
        "keep_duplicate": bool(account.keep_duplicate),
        "suspected_duplicate_of_id": account.suspected_duplicate_of_id,
        "suspected_duplicate": is_suspected_duplicate(account),
        "counted": is_counted(account),
        "home_section": home_section(account),
        "duplicate_of": duplicate_payload(account, accounts_by_id, items),
    }


@bp.get("/accounts")
def list_accounts():
    user_id = current_user_id()
    accounts = Account.query.filter_by(user_id=user_id, is_active=True).order_by(Account.id).all()
    items = {i.id: i for i in PlaidItem.query.filter_by(user_id=user_id).all()}
    by_id = {a.id: a for a in accounts}
    return jsonify({"accounts": [_account_json(a, items, by_id) for a in accounts]})


@bp.patch("/accounts/<int:account_id>")
def patch_account(account_id: int):
    user_id = current_user_id()
    account = Account.query.filter_by(id=account_id, user_id=user_id).first()
    if not account:
        return jsonify({"error": "Account not found"}), 404
    body = request.get_json(silent=True) or {}
    if "is_hidden" in body:
        account.is_hidden = bool(body["is_hidden"])
    if "keep_duplicate" in body:
        account.keep_duplicate = bool(body["keep_duplicate"])
        if account.keep_duplicate:
            account.is_hidden = False
    db.session.commit()
    try:
        refresh_marts_for_user(user_id)
    except Exception:
        db.session.rollback()
    items = {i.id: i for i in PlaidItem.query.filter_by(user_id=user_id).all()}
    accounts = Account.query.filter_by(user_id=user_id, is_active=True).all()
    by_id = {a.id: a for a in accounts}
    return jsonify({"account": _account_json(account, items, by_id)})


@bp.get("/transactions")
def list_transactions():
    user_id = current_user_id()
    limit = min(int(request.args.get("limit", 100)), 500)
    account_id = request.args.get("account_id", type=int)

    q = Transaction.query.filter_by(user_id=user_id)
    if account_id:
        q = q.filter_by(account_id=account_id)
    txns = q.order_by(Transaction.date.desc(), Transaction.id.desc()).limit(limit).all()

    return jsonify(
        {
            "transactions": [
                {
                    "id": t.id,
                    "account_id": t.account_id,
                    "amount": _num(t.amount),
                    "date": t.date.isoformat(),
                    "name": t.name,
                    "merchant_name": t.merchant_name,
                    "pending": t.pending,
                    "category": t.category,
                    "personal_finance_category": t.personal_finance_category,
                    "currency": t.iso_currency_code,
                }
                for t in txns
            ]
        }
    )


@bp.get("/holdings")
def list_holdings():
    user_id = current_user_id()
    holdings = InvestmentHolding.query.filter_by(user_id=user_id).all()
    sec_ids = {h.security_id for h in holdings}
    securities = {
        s.id: s for s in Security.query.filter(Security.id.in_(sec_ids)).all()
    } if sec_ids else {}

    return jsonify(
        {
            "holdings": [
                {
                    "id": h.id,
                    "account_id": h.account_id,
                    "quantity": _num(h.quantity),
                    "institution_price": _num(h.institution_price),
                    "institution_value": _num(h.institution_value),
                    "cost_basis": _num(h.cost_basis),
                    "as_of": h.as_of.isoformat() if h.as_of else None,
                    "security": {
                        "id": securities[h.security_id].id,
                        "name": securities[h.security_id].name,
                        "ticker": securities[h.security_id].ticker_symbol,
                        "type": securities[h.security_id].type,
                    }
                    if h.security_id in securities
                    else None,
                }
                for h in holdings
            ]
        }
    )
