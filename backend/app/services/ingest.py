"""Ingest Plaid payloads into raw, upsert core, then refresh marts."""

from __future__ import annotations

import traceback
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from app.crypto import decrypt_token
from app.extensions import db
from app.models import (
    Account,
    InvestmentHolding,
    PlaidItem,
    RawPayload,
    Security,
    SyncCursor,
    Transaction,
    TransactionCategoryOverride,
)
from app.services import plaid_client
from app.services.classify import attach_override_to_transaction, normalize_text
from app.services.duplicates import flag_duplicate_accounts
from app.services.mart_refresh import refresh_marts_for_user
from app.services.plaid_errors import (
    is_optional_product_error,
    is_reconnect_error,
    parse_plaid_error,
)


def _dec(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _json_safe(value: Any) -> Any:
    """Convert Plaid SDK objects (date, Decimal, Enum, etc.) into JSON-safe values."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "to_dict"):
        return _json_safe(value.to_dict())
    return str(value)


def _store_raw(user_id: int, plaid_item_id: str, source: str, payload: dict) -> None:
    db.session.add(
        RawPayload(
            user_id=user_id,
            plaid_item_id=plaid_item_id,
            source=source,
            payload=_json_safe(payload),
        )
    )


def persist_item_error(item: PlaidItem, exc: Any) -> None:
    parsed = parse_plaid_error(exc)
    item.error = parsed["user_message"]
    item.error_code = parsed["error_code"]
    item.status = "sync_error"
    try:
        _store_raw(
            item.user_id,
            item.plaid_item_id,
            "sync_error",
            {
                "error_code": parsed["error_code"],
                "error_type": parsed.get("error_type"),
                "error_message": parsed.get("error_message"),
                "request_id": parsed.get("request_id"),
                "traceback": traceback.format_exc(),
            },
        )
    except Exception:
        pass


def _upsert_accounts(item: PlaidItem, accounts_payload: dict) -> dict[str, Account]:
    by_plaid: dict[str, Account] = {}
    seen_ids: set[str] = set()
    for acct in accounts_payload.get("accounts") or []:
        plaid_id = acct["account_id"]
        seen_ids.add(plaid_id)
        persistent_id = acct.get("persistent_account_id")
        row = Account.query.filter_by(plaid_account_id=plaid_id).first()
        if not row and persistent_id:
            row = Account.query.filter_by(
                item_id=item.id, persistent_account_id=persistent_id
            ).first()
            if row:
                row.plaid_account_id = plaid_id
        balances = acct.get("balances") or {}
        if not row:
            row = Account(
                user_id=item.user_id,
                item_id=item.id,
                plaid_account_id=plaid_id,
                type=str(acct.get("type") or "other"),
            )
            db.session.add(row)

        row.item_id = item.id
        row.name = acct.get("name")
        row.official_name = acct.get("official_name")
        row.mask = acct.get("mask")
        row.type = str(acct.get("type") or row.type)
        row.subtype = str(acct.get("subtype")) if acct.get("subtype") is not None else None
        row.currency = balances.get("iso_currency_code") or row.currency or "USD"
        row.current_balance = _dec(balances.get("current"))
        row.available_balance = _dec(balances.get("available"))
        row.credit_limit = _dec(balances.get("limit"))
        row.raw_balances = _json_safe(balances)
        row.is_active = True
        # is_hidden / keep_duplicate / suspected_duplicate_of_id are user flags;
        # sync must never overwrite them.
        if persistent_id:
            row.persistent_account_id = persistent_id
        by_plaid[plaid_id] = row

    for existing in Account.query.filter_by(item_id=item.id).all():
        if existing.plaid_account_id not in seen_ids:
            existing.is_active = False

    db.session.flush()
    return by_plaid


def _upsert_transaction(user_id: int, account: Account, txn: dict) -> None:
    plaid_txn_id = txn["transaction_id"]
    row = Transaction.query.filter_by(plaid_transaction_id=plaid_txn_id).first()
    if not row:
        row = Transaction(
            user_id=user_id,
            account_id=account.id,
            plaid_transaction_id=plaid_txn_id,
            amount=_dec(txn.get("amount")) or Decimal("0"),
            date=date.fromisoformat(str(txn["date"])),
        )
        db.session.add(row)

    row.account_id = account.id
    row.amount = _dec(txn.get("amount")) or Decimal("0")
    row.iso_currency_code = txn.get("iso_currency_code")
    row.date = date.fromisoformat(str(txn["date"]))
    auth = txn.get("authorized_date")
    row.authorized_date = date.fromisoformat(str(auth)) if auth else None
    row.name = txn.get("name")
    row.merchant_name = txn.get("merchant_name")
    row.pending = bool(txn.get("pending"))
    row.category = _json_safe(txn.get("category"))
    row.personal_finance_category = _json_safe(txn.get("personal_finance_category"))
    row.payment_channel = (
        str(txn.get("payment_channel")) if txn.get("payment_channel") is not None else None
    )
    row.transaction_type = (
        str(txn.get("transaction_type") or txn.get("transaction_code"))
        if (txn.get("transaction_type") or txn.get("transaction_code")) is not None
        else None
    )
    row.raw = _json_safe(txn)
    db.session.flush()
    attach_override_to_transaction(row)


def _removed_transaction_id(rem: Any) -> str | None:
    if isinstance(rem, str) and rem:
        return rem
    if isinstance(rem, dict):
        tid = rem.get("transaction_id")
        return str(tid) if tid else None
    return None


def _remove_transaction(plaid_txn_id: str) -> None:
    row = Transaction.query.filter_by(plaid_transaction_id=plaid_txn_id).first()
    if not row:
        return
    override = TransactionCategoryOverride.query.filter_by(transaction_id=row.id).first()
    if override:
        override.transaction_id = None
        override.plaid_transaction_id = row.plaid_transaction_id
        override.account_id = row.account_id
        override.amount = row.amount
        override.txn_date = row.date
        override.name_normalized = normalize_text(row.merchant_name or row.name)
        db.session.flush()
    db.session.delete(row)


def _sync_transactions(item: PlaidItem, access_token: str, accounts_by_plaid: dict[str, Account]) -> dict:
    cursor_row = SyncCursor.query.filter_by(
        plaid_item_id=item.plaid_item_id, cursor_type="transactions"
    ).first()
    cursor = cursor_row.cursor_value if cursor_row else None

    added = modified = removed = 0
    has_more = True
    while has_more:
        payload = plaid_client.sync_transactions(access_token, cursor)
        _store_raw(item.user_id, item.plaid_item_id, "transactions_sync", payload)

        for txn in payload.get("added") or []:
            acct = accounts_by_plaid.get(txn.get("account_id"))
            if acct:
                _upsert_transaction(item.user_id, acct, txn)
                added += 1
        for txn in payload.get("modified") or []:
            acct = accounts_by_plaid.get(txn.get("account_id"))
            if acct:
                _upsert_transaction(item.user_id, acct, txn)
                modified += 1
        for raw_removed in payload.get("removed") or []:
            tid = _removed_transaction_id(raw_removed)
            if tid:
                _remove_transaction(tid)
                removed += 1

        cursor = payload.get("next_cursor")
        has_more = bool(payload.get("has_more"))

    if not cursor_row:
        cursor_row = SyncCursor(
            plaid_item_id=item.plaid_item_id,
            cursor_type="transactions",
            cursor_value=cursor,
        )
        db.session.add(cursor_row)
    else:
        cursor_row.cursor_value = cursor

    return {"added": added, "modified": modified, "removed": removed, "skipped": False}


def _sync_transactions_optional(
    item: PlaidItem, access_token: str, accounts_by_plaid: dict[str, Account]
) -> dict:
    """Run transactions/sync; skip (don't fail the Item) when the product isn't available."""
    try:
        return _sync_transactions(item, access_token, accounts_by_plaid)
    except Exception as exc:
        if is_reconnect_error(exc):
            raise
        if is_optional_product_error(exc):
            parsed = parse_plaid_error(exc)
            _store_raw(
                item.user_id,
                item.plaid_item_id,
                "transactions_sync_skipped",
                {
                    "error_code": parsed["error_code"],
                    "error_message": parsed.get("error_message"),
                },
            )
            return {
                "added": 0,
                "modified": 0,
                "removed": 0,
                "skipped": True,
                "skip_reason": parsed["error_code"],
            }
        raise


def _sync_holdings(item: PlaidItem, access_token: str, accounts_by_plaid: dict[str, Account]) -> int:
    try:
        payload = plaid_client.get_investment_holdings(access_token)
    except Exception as exc:
        if is_reconnect_error(exc):
            raise
        parsed = parse_plaid_error(exc)
        # Product may not be enabled for this item
        _store_raw(
            item.user_id,
            item.plaid_item_id,
            "investments_holdings_error",
            {"error": parsed["user_message"], "error_code": parsed["error_code"]},
        )
        return 0

    _store_raw(item.user_id, item.plaid_item_id, "investments_holdings", payload)

    securities_by_plaid: dict[str, Security] = {}
    for sec in payload.get("securities") or []:
        sid = sec.get("security_id")
        if not sid:
            continue
        row = Security.query.filter_by(plaid_security_id=sid).first()
        if not row:
            row = Security(plaid_security_id=sid)
            db.session.add(row)
        row.name = sec.get("name")
        row.ticker_symbol = sec.get("ticker_symbol")
        row.cusip = sec.get("cusip")
        row.isin = sec.get("isin")
        row.type = sec.get("type")
        row.close_price = _dec(sec.get("close_price"))
        row.iso_currency_code = sec.get("iso_currency_code")
        row.raw = _json_safe(sec)
        securities_by_plaid[sid] = row

    db.session.flush()

    count = 0
    for holding in payload.get("holdings") or []:
        acct = accounts_by_plaid.get(holding.get("account_id"))
        sec = securities_by_plaid.get(holding.get("security_id"))
        if not acct or not sec:
            continue
        row = InvestmentHolding.query.filter_by(
            account_id=acct.id, security_id=sec.id
        ).first()
        if not row:
            row = InvestmentHolding(
                user_id=item.user_id,
                account_id=acct.id,
                security_id=sec.id,
            )
            db.session.add(row)
        row.quantity = _dec(holding.get("quantity"))
        row.institution_price = _dec(holding.get("institution_price"))
        row.institution_value = _dec(holding.get("institution_value"))
        row.cost_basis = _dec(holding.get("cost_basis"))
        row.iso_currency_code = holding.get("iso_currency_code")
        as_of = holding.get("institution_price_as_of")
        row.as_of = date.fromisoformat(str(as_of)) if as_of else None
        row.raw = _json_safe(holding)
        count += 1

    return count


def _sync_item_inner(item: PlaidItem) -> dict:
    access_token = decrypt_token(item.access_token_encrypted)

    accounts_payload = plaid_client.get_accounts(access_token)
    _store_raw(item.user_id, item.plaid_item_id, "accounts", accounts_payload)
    accounts_by_plaid = _upsert_accounts(item, accounts_payload)
    flag_duplicate_accounts(item.user_id)

    # Enrich institution name from accounts response if present
    item_meta = accounts_payload.get("item") or {}
    if item_meta.get("institution_id"):
        item.institution_id = item_meta.get("institution_id")

    txn_stats = _sync_transactions_optional(item, access_token, accounts_by_plaid)
    holdings_count = _sync_holdings(item, access_token, accounts_by_plaid)

    item.last_synced_at = datetime.now(timezone.utc)
    item.status = "active"
    item.error = None
    item.error_code = None

    return {
        "item_id": item.id,
        "plaid_item_id": item.plaid_item_id,
        "accounts": len(accounts_by_plaid),
        "transactions": txn_stats,
        "holdings": holdings_count,
        "last_synced_at": item.last_synced_at.isoformat(),
    }


def sync_item(item_id: int) -> dict:
    item = db.session.get(PlaidItem, item_id)
    if not item:
        raise ValueError(f"PlaidItem {item_id} not found")
    if item.status == "disconnected":
        raise ValueError("Item is disconnected; history was kept. Link it again to restore live sync.")

    try:
        result = _sync_item_inner(item)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        item = db.session.get(PlaidItem, item_id)
        if item:
            persist_item_error(item, exc)
            db.session.commit()
        raise

    try:
        mart_stats = refresh_marts_for_user(item.user_id)
    except Exception as exc:
        mart_stats = {"error": str(exc)}
    result["marts"] = mart_stats
    return result
