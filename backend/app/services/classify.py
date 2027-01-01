"""One spend outcome per transaction: included with a category, or excluded with a reason.

Used by budget, forecast category history, and spending marts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Iterable

from app.extensions import db
from app.models import Account, Transaction
from app.models.categorize import MerchantCategoryRule, TransactionCategoryOverride
from app.services.account_buckets import is_hidden_or_unconfirmed_duplicate
from app.services.forecast.categories import (
    DETAILED_SPEND,
    PRIMARY_SPEND_FALLBACK,
    is_credit_card_payment,
)

SPEND_CATEGORIES: dict[str, str] = {
    "spend:groceries": "Groceries",
    "spend:dining": "Dining",
    "spend:housing": "Housing & utilities",
    "spend:transportation": "Transportation",
    "spend:travel": "Travel",
    "spend:entertainment": "Entertainment",
    "spend:medical": "Medical",
    "spend:fees": "Fees",
    "spend:general": "General",
}

HINT_ALLOWED_PRIMARIES = {
    "",
    "FOOD_AND_DRINK",
    "GENERAL_MERCHANDISE",
    "OTHER",
    "UNKNOWN",
}

GAS_PARKING_TOLL_FRAGMENTS = ("GAS", "PARKING", "TOLL")

GROCERY_HINTS = (
    "costco",
    "whole foods",
    "trader joe",
    "safeway",
    "kroger",
    "publix",
    "aldi",
    "wegmans",
    "heb",
    "h-e-b",
    "grocery",
    "supermarket",
    "walmart",
    "target",
    "sams club",
    "sam's club",
    "bj's",
)

DINING_HINTS = (
    "restaurant",
    "cafe",
    "coffee",
    "doordash",
    "uber eats",
    "grubhub",
    "brewery",
    "tavern",
    "pizza",
    "mcdonald",
    "chipotle",
    "starbucks",
)

TRANSFER_PRIMARY = {"TRANSFER_IN", "TRANSFER_OUT"}
TRANSFER_DETAILED_FRAGMENTS = (
    "ACCOUNT_TRANSFER",
    "INTERNAL_ACCOUNT_TRANSFER",
    "INVESTMENT_AND_RETIREMENT",
)

LEGACY_PRIMARY = {
    "food and drink": "FOOD_AND_DRINK",
    "travel": "TRAVEL",
    "transportation": "TRANSPORTATION",
    "shops": "GENERAL_MERCHANDISE",
    "recreation": "ENTERTAINMENT",
    "entertainment": "ENTERTAINMENT",
    "service": "GENERAL_SERVICES",
    "community": "GOVERNMENT_AND_NON_PROFIT",
    "healthcare": "MEDICAL",
    "bank fees": "BANK_FEES",
    "payment": "LOAN_PAYMENTS",
    "transfer": "TRANSFER_OUT",
}

SPEND_ACCOUNT_TYPES = {"credit", "depository"}

DEFAULT_MERCHANT_RULES: tuple[dict[str, Any], ...] = (
    {"pattern": "nespresso", "match_type": "contains", "category_key": "spend:groceries", "priority": 80},
    {"pattern": "costco gas", "match_type": "contains", "category_key": "spend:transportation", "priority": 200},
    {"pattern": "tesla", "match_type": "contains", "category_key": "spend:transportation", "priority": 80},
    {"pattern": "cot*flt", "match_type": "contains", "category_key": "spend:travel", "priority": 80},
    {"pattern": "cot*car", "match_type": "contains", "category_key": "spend:travel", "priority": 80},
    {"pattern": "uchi", "match_type": "contains", "category_key": "spend:dining", "priority": 80},
    {"pattern": "the mayors house", "match_type": "contains", "category_key": "spend:dining", "priority": 80},
    {"pattern": "ldu", "match_type": "contains", "category_key": "spend:dining", "priority": 80},
    {"pattern": "total wine", "match_type": "contains", "category_key": "spend:general", "priority": 80},
    {"pattern": "uptown liquors", "match_type": "contains", "category_key": "spend:general", "priority": 80},
    {"pattern": "rhythm energy", "match_type": "contains", "category_key": "spend:housing", "priority": 80},
    {"pattern": "driving range", "match_type": "contains", "category_key": "spend:entertainment", "priority": 80},
    {"pattern": "golf ranch", "match_type": "contains", "category_key": "spend:entertainment", "priority": 80},
    {"pattern": "cedar crest", "match_type": "contains", "category_key": "spend:entertainment", "priority": 80},
    {"pattern": "keeton park", "match_type": "contains", "category_key": "spend:entertainment", "priority": 80},
    {"pattern": "hbo max", "match_type": "contains", "category_key": "spend:entertainment", "priority": 80},
    {"pattern": "crunchyroll", "match_type": "contains", "category_key": "spend:entertainment", "priority": 80},
    {"pattern": "xbox", "match_type": "contains", "category_key": "spend:entertainment", "priority": 80},
)


def normalize_text(value: str | None) -> str:
    return " ".join((value or "").lower().replace("*", " ").split())


def _contains_regex(pattern: str) -> re.Pattern[str]:
    chunks = [re.escape(chunk) for chunk in re.split(r"\*+", pattern.lower()) if chunk]
    if not chunks:
        return re.compile(r"$^")
    body = ".*?".join(chunks)
    return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)


def pattern_matches(match_type: str, pattern: str, *haystacks: str) -> bool:
    kind = (match_type or "contains").strip().lower()
    pat = " ".join((pattern or "").lower().split())
    if not pat:
        return False
    if kind == "exact":
        want = normalize_text(pat)
        return any(normalize_text(h) == want for h in haystacks if h)
    rx = _contains_regex(pat)
    return any(bool(rx.search(h or "")) for h in haystacks)


def _pfc(txn: Any) -> dict:
    raw = getattr(txn, "personal_finance_category", None)
    if isinstance(txn, dict):
        raw = txn.get("personal_finance_category")
    return raw if isinstance(raw, dict) else {}


def pfc_codes(txn: Any) -> tuple[str | None, str | None]:
    pfc = _pfc(txn)
    primary = str(pfc.get("primary") or "").upper() or None
    detailed = str(pfc.get("detailed") or "").upper() or None
    if primary or detailed:
        return primary, detailed
    legacy = getattr(txn, "category", None)
    if isinstance(txn, dict):
        legacy = txn.get("category")
    if isinstance(legacy, list) and legacy:
        mapped = LEGACY_PRIMARY.get(str(legacy[0]).strip().lower())
        return mapped, None
    return None, None


def merchant_fields(txn: Any) -> tuple[str, str]:
    if isinstance(txn, dict):
        return str(txn.get("merchant_name") or ""), str(txn.get("name") or "")
    return str(getattr(txn, "merchant_name", None) or ""), str(getattr(txn, "name", None) or "")


def is_transfer_txn(txn: Any) -> bool:
    primary, detailed = pfc_codes(txn)
    primary_u = primary or ""
    detailed_u = detailed or ""
    if primary_u in TRANSFER_PRIMARY:
        return True
    if any(frag in primary_u or frag in detailed_u for frag in TRANSFER_DETAILED_FRAGMENTS):
        return True
    merchant, name = merchant_fields(txn)
    blob = f"{merchant} {name}".lower()
    if "transfer" in blob and "keep the change" not in blob:
        return True
    return False


def is_loan_payment_txn(txn: Any) -> bool:
    primary, detailed = pfc_codes(txn)
    primary_u = primary or ""
    detailed_u = detailed or ""
    if is_credit_card_payment(primary, detailed):
        return False
    return primary_u == "LOAN_PAYMENTS" or detailed_u.startswith("LOAN_PAYMENTS")


def is_card_payment_txn(txn: Any) -> bool:
    primary, detailed = pfc_codes(txn)
    return is_credit_card_payment(primary, detailed)


def category_label(category_key: str) -> str:
    if category_key in SPEND_CATEGORIES:
        return SPEND_CATEGORIES[category_key]
    suffix = category_key.split(":", 1)[-1].replace("_", " ")
    return suffix.title() if suffix else "General"


@dataclass
class SpendOutcome:
    included: bool
    reason: str
    category_key: str | None = None
    label: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "included": self.included,
            "reason": self.reason,
            "category_key": self.category_key,
            "label": self.label,
        }


def _included(category_key: str, reason: str) -> SpendOutcome:
    if category_key not in SPEND_CATEGORIES:
        category_key = "spend:general"
    return SpendOutcome(
        included=True,
        reason=reason,
        category_key=category_key,
        label=category_label(category_key),
    )


def _excluded(reason: str) -> SpendOutcome:
    return SpendOutcome(included=False, reason=reason)


def _sort_rules(rules: Iterable[MerchantCategoryRule]) -> list[MerchantCategoryRule]:
    def key(rule: MerchantCategoryRule):
        exact = 0 if (rule.match_type or "").lower() == "exact" else 1
        return (exact, -int(rule.priority or 0), -len(rule.pattern or ""), int(rule.id or 0))

    return sorted((r for r in rules if r.enabled), key=key)


def matching_rule(
    txn: Any, rules: Iterable[MerchantCategoryRule]
) -> MerchantCategoryRule | None:
    merchant, name = merchant_fields(txn)
    for rule in _sort_rules(rules):
        if pattern_matches(rule.match_type, rule.pattern, merchant, name):
            return rule
    return None


def _hint_match(blob: str, hints: tuple[str, ...]) -> bool:
    return any(_contains_regex(h).search(blob) for h in hints)


def _heuristic_category(txn: Any) -> tuple[str, str]:
    """PFC / hint fallback once overrides, transfers, and merchant rules are done."""
    primary, detailed = pfc_codes(txn)
    primary_u = (primary or "").upper()
    detailed_u = (detailed or "").upper()
    merchant, name = merchant_fields(txn)
    blob = f"{merchant} {name}"

    if detailed_u and any(frag in detailed_u for frag in GAS_PARKING_TOLL_FRAGMENTS):
        if detailed_u.startswith("TRANSPORTATION") or primary_u == "TRANSPORTATION":
            return "spend:transportation", "heuristic_gas_parking_toll"

    if detailed_u in DETAILED_SPEND:
        suffix, _label = DETAILED_SPEND[detailed_u]
        return f"spend:{suffix}", "detailed_pfc"

    if primary_u in HINT_ALLOWED_PRIMARIES or not primary_u:
        if _hint_match(blob, GROCERY_HINTS):
            return "spend:groceries", "name_hint"
        if _hint_match(blob, DINING_HINTS):
            return "spend:dining", "name_hint"

    if primary_u == "FOOD_AND_DRINK":
        return "spend:dining", "primary_food"

    if primary_u == "LOAN_PAYMENTS" or detailed_u.startswith("LOAN_PAYMENTS"):
        return "spend:general", "loan_fallback"

    suffix, _label = PRIMARY_SPEND_FALLBACK.get(primary_u, ("general", "General"))
    reason = "primary_pfc" if primary_u in PRIMARY_SPEND_FALLBACK else "general_fallback"
    return f"spend:{suffix}", reason


def classify_spend(
    txn: Any,
    account: Account | None,
    *,
    rules: Iterable[MerchantCategoryRule] = (),
    override_key: str | None = None,
) -> SpendOutcome:
    if is_hidden_or_unconfirmed_duplicate(account):
        return _excluded("hidden_or_duplicate")
    pending = getattr(txn, "pending", None)
    if isinstance(txn, dict):
        pending = txn.get("pending")
    if pending:
        return _excluded("pending")

    amount = getattr(txn, "amount", None)
    if isinstance(txn, dict):
        amount = txn.get("amount")
    try:
        dec = Decimal(str(amount or 0))
    except Exception:
        dec = Decimal("0")
    if dec <= 0:
        return _excluded("not_outflow")

    acct_type = ((account.type if account else "") or "").strip().lower()
    if acct_type not in SPEND_ACCOUNT_TYPES:
        return _excluded("unsupported_account")

    if override_key:
        return _included(override_key, "transaction_override")

    rule = matching_rule(txn, rules)
    transfer = is_transfer_txn(txn)
    card_pay = is_card_payment_txn(txn)
    loan_pay = is_loan_payment_txn(txn)
    if transfer or card_pay or loan_pay:
        if rule:
            return _included(rule.category_key, "merchant_rule")
        if card_pay:
            return _excluded("card_payment")
        if loan_pay:
            return _excluded("loan_payment")
        return _excluded("transfer")

    if rule:
        return _included(rule.category_key, "merchant_rule")

    key, reason = _heuristic_category(txn)
    return _included(key, reason)


@dataclass
class ClassifyContext:
    user_id: int
    rules: list[MerchantCategoryRule] = field(default_factory=list)
    overrides: dict[int, str] = field(default_factory=dict)

    def classify(self, txn: Transaction, account: Account | None) -> SpendOutcome:
        override = self.overrides.get(txn.id) if txn.id else None
        return classify_spend(txn, account, rules=self.rules, override_key=override)


def ensure_default_merchant_rules(user_id: int) -> list[MerchantCategoryRule]:
    existing = {
        (row.pattern, row.match_type): row
        for row in MerchantCategoryRule.query.filter_by(user_id=user_id).all()
    }
    created = False
    for spec in DEFAULT_MERCHANT_RULES:
        key = (spec["pattern"], spec["match_type"])
        if key in existing:
            continue
        row = MerchantCategoryRule(
            user_id=user_id,
            pattern=spec["pattern"],
            match_type=spec["match_type"],
            category_key=spec["category_key"],
            priority=int(spec.get("priority") or 100),
            enabled=True,
            is_default=True,
        )
        db.session.add(row)
        existing[key] = row
        created = True
    if created:
        db.session.commit()
    return list(existing.values())


def load_classify_context(user_id: int) -> ClassifyContext:
    rules = ensure_default_merchant_rules(user_id)
    enabled = [r for r in rules if r.enabled]
    overrides = {
        row.transaction_id: row.category_key
        for row in TransactionCategoryOverride.query.filter_by(user_id=user_id).all()
        if row.transaction_id
    }
    return ClassifyContext(user_id=user_id, rules=enabled, overrides=overrides)


def attach_override_to_transaction(txn: Transaction) -> None:
    """Re-link a stored override after sync upsert / pending→posted."""
    if not txn.plaid_transaction_id and not txn.id:
        return
    row = None
    if txn.plaid_transaction_id:
        row = (
            TransactionCategoryOverride.query.filter_by(
                user_id=txn.user_id, plaid_transaction_id=txn.plaid_transaction_id
            )
            .order_by(TransactionCategoryOverride.id.desc())
            .first()
        )
    raw = txn.raw if isinstance(getattr(txn, "raw", None), dict) else {}
    pending_id = raw.get("pending_transaction_id") if raw else None
    if row is None and pending_id:
        row = (
            TransactionCategoryOverride.query.filter_by(
                user_id=txn.user_id, plaid_transaction_id=pending_id
            )
            .order_by(TransactionCategoryOverride.id.desc())
            .first()
        )
    if row is None:
        name_n = normalize_text(txn.merchant_name or txn.name)
        q = TransactionCategoryOverride.query.filter_by(
            user_id=txn.user_id,
            account_id=txn.account_id,
            amount=txn.amount,
            txn_date=txn.date,
            name_normalized=name_n,
        )
        row = q.filter(TransactionCategoryOverride.transaction_id.is_(None)).first()
        if row is None:
            row = q.first()
    if row is None:
        return
    row.transaction_id = txn.id
    row.plaid_transaction_id = txn.plaid_transaction_id
    row.account_id = txn.account_id
    row.amount = txn.amount
    row.txn_date = txn.date
    row.name_normalized = normalize_text(txn.merchant_name or txn.name)
