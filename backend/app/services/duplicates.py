"""Flag likely duplicate accounts copied onto the wrong Plaid Item."""

from __future__ import annotations

from difflib import SequenceMatcher

from app.extensions import db
from app.models import Account, PlaidItem


def _norm(value: str | None) -> str:
    return " ".join((value or "").lower().replace("-", " ").replace("_", " ").split())


def names_similar(left: str | None, right: str | None) -> bool:
    a, b = _norm(left), _norm(right)
    if not a or not b:
        return True
    if a == b or a in b or b in a:
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.72


def _match_key(account: Account) -> tuple[str, str] | None:
    mask = (account.mask or "").strip()
    acct_type = _norm(account.type)
    if not mask or not acct_type:
        return None
    return (mask, acct_type)


def _subtype_compatible(left: Account, right: Account) -> bool:
    a, b = _norm(left.subtype), _norm(right.subtype)
    if not a or not b:
        return True
    return a == b or a in b or b in a


def accounts_look_alike(left: Account, right: Account) -> bool:
    if left.id == right.id or left.item_id == right.item_id:
        return False
    key_l, key_r = _match_key(left), _match_key(right)
    if not key_l or key_l != key_r:
        return False
    if not _subtype_compatible(left, right):
        return False
    left_name = " ".join(filter(None, [left.name, left.official_name]))
    right_name = " ".join(filter(None, [right.name, right.official_name]))
    return names_similar(left_name, right_name)


def flag_duplicate_accounts(user_id: int) -> list[dict]:
    """Mark newer copies of the same mask+type+name on a different Item.

    Does not hide accounts. Suspected copies are excluded from totals until the
    user hides them or marks keep_duplicate. Never overwrites keep_duplicate.
    """
    accounts = (
        Account.query.filter_by(user_id=user_id, is_active=True)
        .order_by(Account.id.asc())
        .all()
    )
    flagged: list[dict] = []
    for newer in accounts:
        if newer.keep_duplicate:
            continue
        original = None
        for older in accounts:
            if older.id >= newer.id:
                break
            if accounts_look_alike(older, newer):
                original = older
                break
        if original is None:
            if newer.suspected_duplicate_of_id and not newer.keep_duplicate:
                newer.suspected_duplicate_of_id = None
            continue
        if newer.suspected_duplicate_of_id != original.id:
            newer.suspected_duplicate_of_id = original.id
        flagged.append(
            {
                "account_id": newer.id,
                "original_account_id": original.id,
                "mask": newer.mask,
                "name": newer.name,
            }
        )
    db.session.flush()
    return flagged


def duplicate_payload(account: Account, accounts_by_id: dict[int, Account], items: dict[int, PlaidItem]) -> dict | None:
    orig_id = account.suspected_duplicate_of_id
    if not orig_id:
        return None
    orig = accounts_by_id.get(orig_id)
    if not orig:
        return {"account_id": orig_id}
    inst = items.get(orig.item_id)
    return {
        "account_id": orig.id,
        "name": orig.name,
        "mask": orig.mask,
        "institution_name": inst.institution_name if inst else None,
        "item_id": orig.item_id,
    }
