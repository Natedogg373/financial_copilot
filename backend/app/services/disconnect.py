"""Disconnect a Plaid Item: remove at Plaid, then purge local rows."""

from __future__ import annotations

from sqlalchemy import delete

from app.crypto import decrypt_token
from app.extensions import db
from app.models import (
    Account,
    AccountBalanceDaily,
    CreditLiability,
    InvestmentHolding,
    PlaidItem,
    RawPayload,
    SpendingByCategoryMonthly,
    SyncCursor,
    Transaction,
)
from app.services import plaid_client
from app.services.mart_refresh import refresh_marts_for_user


def disconnect_item(item_id: int, user_id: int) -> dict:
    item = db.session.get(PlaidItem, item_id)
    if not item or item.user_id != user_id:
        raise LookupError("Item not found")

    plaid_item_id = item.plaid_item_id
    institution_name = item.institution_name
    plaid_removed = False
    plaid_error = None

    # Best-effort remove at Plaid first so the connection slot is freed.
    try:
        access_token = decrypt_token(item.access_token_encrypted)
        plaid_client.remove_item(access_token)
        plaid_removed = True
    except Exception as exc:
        # Still purge locally so the UI stays consistent; surface Plaid error.
        plaid_error = str(exc)

    accounts = Account.query.filter_by(item_id=item.id).all()
    account_ids = [a.id for a in accounts]

    if account_ids:
        # Remove all app-visible data for this institution's accounts.
        db.session.execute(
            delete(Transaction).where(Transaction.account_id.in_(account_ids))
        )
        db.session.execute(
            delete(InvestmentHolding).where(InvestmentHolding.account_id.in_(account_ids))
        )
        db.session.execute(
            delete(CreditLiability).where(CreditLiability.account_id.in_(account_ids))
        )
        db.session.execute(
            delete(AccountBalanceDaily).where(AccountBalanceDaily.account_id.in_(account_ids))
        )
        db.session.execute(
            delete(SpendingByCategoryMonthly).where(
                SpendingByCategoryMonthly.account_id.in_(account_ids)
            )
        )
        db.session.execute(delete(Account).where(Account.id.in_(account_ids)))

    db.session.execute(
        delete(SyncCursor).where(SyncCursor.plaid_item_id == plaid_item_id)
    )
    db.session.execute(
        delete(RawPayload).where(RawPayload.plaid_item_id == plaid_item_id)
    )
    db.session.delete(item)
    db.session.commit()

    # Rebuild net worth / cashflow / spending from whatever remains.
    marts = refresh_marts_for_user(user_id)

    return {
        "disconnected": True,
        "item_id": item_id,
        "plaid_item_id": plaid_item_id,
        "institution_name": institution_name,
        "accounts_removed": len(account_ids),
        "plaid_removed": plaid_removed,
        "plaid_error": plaid_error,
        "marts": marts,
    }
