"""Detect a newly Linked Item that would duplicate an existing connection."""

from __future__ import annotations

from app.models import Account, PlaidItem
from app.services.plaid_errors import item_needs_reconnect


def _keys_for_account(mask: str | None, acct_type: str | None, name: str | None) -> set[tuple]:
    keys: set[tuple] = set()
    mask_n = (mask or "").strip()
    type_n = (acct_type or "").strip().lower()
    name_n = (name or "").strip().lower()
    if mask_n and type_n:
        keys.add(("mask", mask_n, type_n))
    if name_n and type_n:
        keys.add(("name", name_n, type_n))
    return keys


def match_link_metadata(user_id: int, metadata: dict) -> dict | None:
    """Return a conflict if Link metadata overlaps an existing Item's accounts.

    Matching uses institution_id plus account mask+type (and name+type as fallback).
    """
    institution = metadata.get("institution") or {}
    institution_id = institution.get("institution_id")
    incoming = metadata.get("accounts") or []
    if not institution_id or not incoming:
        return None

    incoming_keys: set[tuple] = set()
    for acct in incoming:
        incoming_keys |= _keys_for_account(acct.get("mask"), acct.get("type"), acct.get("name"))
    if not incoming_keys:
        return None

    items = PlaidItem.query.filter_by(user_id=user_id, institution_id=institution_id).all()
    best = None
    best_matches: list[dict] = []
    for item in items:
        existing = Account.query.filter_by(item_id=item.id).all()
        matched = []
        for acct in existing:
            keys = _keys_for_account(acct.mask, acct.type, acct.name)
            if keys & incoming_keys:
                matched.append(
                    {
                        "id": acct.id,
                        "name": acct.name,
                        "mask": acct.mask,
                        "type": acct.type,
                    }
                )
        if matched and (best is None or item.status != "disconnected"):
            best = item
            best_matches = matched
            if item.status != "disconnected":
                break

    if not best:
        return None

    if best.status == "disconnected":
        action = "restore_disconnected"
        message = (
            f"{best.institution_name or 'This institution'} was disconnected earlier and its "
            "history is still stored. Cancel and leave it disconnected, or confirm to create a "
            "new live connection (history stays on the old item and is hidden from net worth)."
        )
    elif item_needs_reconnect(best):
        action = "reconnect"
        message = (
            f"{best.institution_name or 'This institution'} is already linked and needs "
            "Reconnect — not a new connection. Using Connect would duplicate accounts and "
            "double-count spending. Cancel, then click Reconnect on the existing item."
        )
    else:
        action = "already_linked"
        message = (
            f"{best.institution_name or 'This institution'} is already linked. "
            "Connecting again would create duplicate accounts. Cancel unless you really want a "
            "second connection."
        )

    return {
        "item": best,
        "matched_accounts": best_matches,
        "action": action,
        "message": message,
    }
