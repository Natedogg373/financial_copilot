"""Disconnect a Plaid Item.

Default is a *soft* disconnect: remove the Item at Plaid (frees a connection
slot) but keep local accounts, transactions, holdings, and payloads. Accounts
are marked inactive so they drop out of live net worth.

Pass ``purge=True`` to delete local history. Purge never runs if the Plaid
remove call failed — stored history is the thing that must survive.
"""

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
from app.services.plaid_errors import parse_plaid_error


def disconnect_item(item_id: int, user_id: int, *, purge: bool = False) -> dict:
    item = db.session.get(PlaidItem, item_id)
    if not item or item.user_id != user_id:
        raise LookupError("Item not found")

    plaid_item_id = item.plaid_item_id
    institution_name = item.institution_name
    plaid_removed = False
    plaid_error = None

    try:
        access_token = decrypt_token(item.access_token_encrypted)
        plaid_client.remove_item(access_token)
        plaid_removed = True
    except Exception as exc:
        plaid_error = parse_plaid_error(exc)["user_message"]

    accounts = Account.query.filter_by(item_id=item.id).all()
    account_ids = [a.id for a in accounts]
    transaction_count = 0
    if account_ids:
        transaction_count = Transaction.query.filter(
            Transaction.account_id.in_(account_ids)
        ).count()

    if purge:
        if not plaid_removed:
            return {
                "disconnected": False,
                "purged": False,
                "history_kept": True,
                "item_id": item_id,
                "plaid_item_id": plaid_item_id,
                "institution_name": institution_name,
                "accounts_kept": len(account_ids),
                "transactions_kept": transaction_count,
                "plaid_removed": False,
                "plaid_error": plaid_error,
                "error": (
                    "Plaid removal failed, so local history was not deleted. "
                    "Retry, or disconnect without deleting history."
                ),
            }
        _purge_local(item, plaid_item_id, account_ids)
        marts = refresh_marts_for_user(user_id)
        return {
            "disconnected": True,
            "purged": True,
            "history_kept": False,
            "item_id": item_id,
            "plaid_item_id": plaid_item_id,
            "institution_name": institution_name,
            "accounts_removed": len(account_ids),
            "plaid_removed": True,
            "plaid_error": None,
            "marts": marts,
        }

    item.status = "disconnected"
    item.error = None
    item.error_code = None
    for acct in accounts:
        acct.is_active = False
    db.session.commit()

    marts = refresh_marts_for_user(user_id)
    return {
        "disconnected": True,
        "purged": False,
        "history_kept": True,
        "item_id": item_id,
        "plaid_item_id": plaid_item_id,
        "institution_name": institution_name,
        "accounts_kept": len(account_ids),
        "transactions_kept": transaction_count,
        "plaid_removed": plaid_removed,
        "plaid_error": plaid_error,
        "marts": marts,
    }


def _purge_local(item: PlaidItem, plaid_item_id: str, account_ids: list[int]) -> None:
    if account_ids:
        db.session.execute(delete(Transaction).where(Transaction.account_id.in_(account_ids)))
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

    db.session.execute(delete(SyncCursor).where(SyncCursor.plaid_item_id == plaid_item_id))
    db.session.execute(delete(RawPayload).where(RawPayload.plaid_item_id == plaid_item_id))
    db.session.delete(item)
    db.session.commit()
