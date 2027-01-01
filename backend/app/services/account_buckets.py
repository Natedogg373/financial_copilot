"""Classify accounts into home sections and whether they count in totals."""

from __future__ import annotations

from app.models import Account

LIABILITY_TYPES = {"credit", "loan"}

RETIREMENT_SUBTYPES = {
    "401k",
    "403b",
    "457b",
    "529",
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

CASH_SUBTYPES = {
    "checking",
    "savings",
    "cd",
    "money market",
    "money market fund",
    "cash",
    "cash management",
    "prepaid",
    "paypal",
    "ebt",
}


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
    """Return 'liability', 'retirement', or 'liquid' (cash + brokerage)."""
    section = home_section(account)
    if section == "liabilities":
        return "liability"
    if section == "retirement":
        return "retirement"
    return "liquid"


def home_section(account: Account) -> str:
    """Return cash | investments | retirement | liabilities."""
    acct_type = _norm(account.type)
    subtype = _norm(account.subtype)
    if acct_type in LIABILITY_TYPES:
        return "liabilities"
    if is_retirement_account(account):
        return "retirement"
    if subtype in CASH_SUBTYPES or acct_type in {"depository"}:
        return "cash"
    if acct_type in {"investment", "brokerage"}:
        return "investments"
    return "cash"


def is_counted(account: Account) -> bool:
    """Whether this account contributes to live net worth and Home breakdowns.

    Spend analysis (budget, forecast category history, spending marts) uses
    ``is_hidden_or_unconfirmed_duplicate`` instead so soft-disconnected
    accounts still contribute historical transactions.
    """
    if not account.is_active:
        return False
    if getattr(account, "is_hidden", False):
        return False
    if getattr(account, "suspected_duplicate_of_id", None) and not getattr(
        account, "keep_duplicate", False
    ):
        return False
    return True


def is_suspected_duplicate(account: Account) -> bool:
    return bool(
        getattr(account, "suspected_duplicate_of_id", None)
        and not getattr(account, "keep_duplicate", False)
    )


def is_hidden_or_unconfirmed_duplicate(account: Account | None) -> bool:
    """Spend analysis filter. Does not use is_active — disconnected Items keep history."""
    if account is None:
        return False
    if getattr(account, "is_hidden", False):
        return True
    return is_suspected_duplicate(account)
