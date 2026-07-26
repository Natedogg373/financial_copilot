"""Classify accounts into liquid assets, retirement assets, or liabilities."""

from __future__ import annotations

from app.models import Account

LIABILITY_TYPES = {"credit", "loan"}

# Plaid subtypes (and common variants) treated as retirement / tax-advantaged.
RETIREMENT_SUBTYPES = {
    "401k",
    "403b",
    "457b",
    "529",  # education savings — tax-advantaged; grouped with retirement vehicles
    "ira",
    "roth",
    "sep",
    "sep ira",
    "simple ira",
    "simple_ira",
    "pension",
    "retirement",
    "profit sharing",
    "profit_sharing",
    "thrift savings plan",
    "thrift_savings_plan",
    "stock plan",
    "stock_plan",
    "keogh",
    "sarsep",
    "hsa",
    "health savings account",
}

RETIREMENT_NAME_TOKENS = (
    "401k",
    "401(k)",
    "403b",
    "403(b)",
    "457b",
    "457(b)",
    "ira",
    "roth",
    "pension",
    "retire",
    "hsa",
    "sep ira",
    "simple ira",
    "tsp",
    "thrift savings",
)


def _norm(value: str | None) -> str:
    return (value or "").strip().lower().replace("-", " ").replace("_", " ")


def is_retirement_account(account: Account) -> bool:
    subtype = _norm(account.subtype)
    if subtype in RETIREMENT_SUBTYPES or subtype.replace(" ", "") in {
        s.replace(" ", "") for s in RETIREMENT_SUBTYPES
    }:
        return True

    haystack = " ".join(
        filter(
            None,
            [
                _norm(account.subtype),
                _norm(account.name),
                _norm(account.official_name),
            ],
        )
    )
    return any(token in haystack for token in RETIREMENT_NAME_TOKENS)


def asset_bucket(account: Account) -> str:
    """Return 'liability', 'retirement', or 'liquid'."""
    acct_type = _norm(account.type)
    if acct_type in LIABILITY_TYPES:
        return "liability"
    if is_retirement_account(account):
        return "retirement"
    return "liquid"
