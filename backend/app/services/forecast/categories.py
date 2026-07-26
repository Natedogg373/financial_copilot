"""Map Plaid PFC categories into coarser forecast buckets."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

# Detailed PFC → (bucket_key_suffix, label) for spend
DETAILED_SPEND: dict[str, tuple[str, str]] = {
    # Groceries
    "FOOD_AND_DRINK_GROCERIES": ("groceries", "Groceries"),
    "GENERAL_MERCHANDISE_SUPERSTORES": ("groceries", "Groceries"),  # Costco, etc.
    # Dining / bars / restaurants
    "FOOD_AND_DRINK_RESTAURANT": ("dining", "Dining"),
    "FOOD_AND_DRINK_FAST_FOOD": ("dining", "Dining"),
    "FOOD_AND_DRINK_COFFEE": ("dining", "Dining"),
    "FOOD_AND_DRINK_BEER_WINE_AND_LIQUOR": ("dining", "Dining"),
    "FOOD_AND_DRINK_VENDING_MACHINES": ("dining", "Dining"),
    # Housing
    "RENT_AND_UTILITIES_RENT": ("housing", "Housing & utilities"),
    "RENT_AND_UTILITIES_GAS_AND_ELECTRICITY": ("housing", "Housing & utilities"),
    "RENT_AND_UTILITIES_TELEPHONE": ("housing", "Housing & utilities"),
    "RENT_AND_UTILITIES_INTERNET_AND_CABLE": ("housing", "Housing & utilities"),
    "RENT_AND_UTILITIES_WATER": ("housing", "Housing & utilities"),
    "RENT_AND_UTILITIES_SEWAGE_AND_WASTE_MANAGEMENT": ("housing", "Housing & utilities"),
    "RENT_AND_UTILITIES_OTHER_UTILITIES": ("housing", "Housing & utilities"),
}

PRIMARY_SPEND_FALLBACK: dict[str, tuple[str, str]] = {
    "FOOD_AND_DRINK": ("dining", "Dining"),
    "TRANSPORTATION": ("transportation", "Transportation"),
    "TRAVEL": ("travel", "Travel"),
    "ENTERTAINMENT": ("entertainment", "Entertainment"),
    "RENT_AND_UTILITIES": ("housing", "Housing & utilities"),
    "MEDICAL": ("medical", "Medical"),
    "BANK_FEES": ("fees", "Fees"),
    "GENERAL_MERCHANDISE": ("general", "General"),
    "GENERAL_SERVICES": ("general", "General"),
    "HOME_IMPROVEMENT": ("general", "General"),
    "PERSONAL_CARE": ("general", "General"),
    "GOVERNMENT_AND_NON_PROFIT": ("general", "General"),
    "OTHER": ("general", "General"),
}

GROCERY_NAME_HINTS = (
    "costco",
    "whole foods",
    "trader joe",
    "safeway",
    "kroger",
    "publix",
    "aldi",
    "wegmans",
    "heb ",
    "h-e-b",
    "grocery",
    "supermarket",
    "walmart",
    "target",
    "sams club",
    "sam's club",
    "bj's",
)

DINING_NAME_HINTS = (
    "restaurant",
    " cafe",
    "coffee",
    "doordash",
    "uber eats",
    "grubhub",
    "bar ",
    "brewery",
    "tavern",
    "pizza",
    "mcdonald",
    "chipotle",
    "starbucks",
)


# Salary / wages only — interest and app inflows go to other income
SALARY_DETAILED = {
    "INCOME_SALARY",
    "INCOME_WAGES",
    "INCOME_EMPLOYER",
}

OTHER_INCOME_DETAILED = {
    "INCOME_INTEREST_EARNED",
    "INCOME_DIVIDENDS",
    "INCOME_RETIREMENT_PENSION",
    "INCOME_TAX_REFUND",
    "INCOME_UNEMPLOYMENT",
    "INCOME_OTHER",
    "INCOME_CONTRACTOR",
}

# Plaid detailed codes that are external app/person inflows (not internal bank moves)
EXTERNAL_TRANSFER_IN_DETAILED = {
    "TRANSFER_IN_TRANSFER_IN_FROM_APPS",
}

EXTERNAL_INFLOW_NAME_HINTS = (
    "venmo",
    "zelle",
    "paypal",
    "cash app",
    "cashapp",
    "apple cash",
    "squareup",
    "square cash",
)

INTERNAL_TRANSFER_DETAILED = {
    "TRANSFER_IN_ACCOUNT_TRANSFER",
    "TRANSFER_IN_INTERNAL_ACCOUNT_TRANSFER",
    "TRANSFER_OUT_ACCOUNT_TRANSFER",
    "TRANSFER_OUT_INTERNAL_ACCOUNT_TRANSFER",
    "TRANSFER_OUT_INVESTMENT_AND_RETIREMENT_FUNDS",
}


def _name_blob(txn_like: Any) -> str:
    parts = [
        getattr(txn_like, "name", None) or "",
        getattr(txn_like, "merchant_name", None) or "",
    ]
    if isinstance(txn_like, dict):
        parts = [txn_like.get("name") or "", txn_like.get("merchant_name") or ""]
    return " ".join(parts).lower()


def map_spend_category(
    primary: str | None,
    detailed: str | None = None,
    txn_like: Any = None,
) -> tuple[str, str]:
    detailed_u = (detailed or "").upper()
    primary_u = (primary or "OTHER").upper()

    if detailed_u in DETAILED_SPEND:
        suffix, label = DETAILED_SPEND[detailed_u]
        return f"spend:{suffix}", label

    # Merchant / name heuristics before coarse primary fallback
    blob = _name_blob(txn_like) if txn_like is not None else ""
    if primary_u in {"FOOD_AND_DRINK", "GENERAL_MERCHANDISE"} or any(
        h in blob for h in GROCERY_NAME_HINTS + DINING_NAME_HINTS
    ):
        if any(h in blob for h in GROCERY_NAME_HINTS):
            return "spend:groceries", "Groceries"
        if any(h in blob for h in DINING_NAME_HINTS):
            return "spend:dining", "Dining"

    if primary_u == "FOOD_AND_DRINK":
        # Unspecified food → dining (restaurants more common than ambiguous grocery)
        return "spend:dining", "Dining"

    # Plaid parks card payoffs / EWA / misc under LOAN_PAYMENTS — never treat as spend.
    # Real loans (mortgage, car, etc.) should be added as plan insertions.
    if primary_u == "LOAN_PAYMENTS" or detailed_u.startswith("LOAN_PAYMENTS"):
        return "spend:excluded_loan", "Excluded"

    suffix, label = PRIMARY_SPEND_FALLBACK.get(primary_u, ("general", "General"))
    return f"spend:{suffix}", label


def map_income_category(
    primary: str | None,
    detailed: str | None = None,
    txn_like: Any = None,
) -> tuple[str, str] | None:
    """Map to salary or other income, or None if not forecast income."""
    primary_u = (primary or "").upper()
    detailed_u = (detailed or "").upper()
    blob = _name_blob(txn_like) if txn_like is not None else ""

    if primary_u == "INCOME":
        if detailed_u in OTHER_INCOME_DETAILED or "INTEREST" in detailed_u or "DIVIDEND" in detailed_u:
            return "income:other", "Other income"
        if detailed_u in SALARY_DETAILED or "SALARY" in detailed_u or "WAGE" in detailed_u:
            return "income:salary", "Income (salary)"
        # Unspecified INCOME → salary (paychecks are the common case)
        if detailed_u in {"", "INCOME_OTHER"} or detailed_u == "INCOME":
            return "income:salary", "Income (salary)"
        # Contractor / misc INCOME_* → other
        return "income:other", "Other income"

    # External person/app inflows (Venmo rent, friend paybacks) — not internal transfers
    if detailed_u in INTERNAL_TRANSFER_DETAILED:
        return None
    if detailed_u in EXTERNAL_TRANSFER_IN_DETAILED or any(h in blob for h in EXTERNAL_INFLOW_NAME_HINTS):
        return "income:other", "Other income"
    if primary_u == "TRANSFER_IN" and "ACCOUNT_TRANSFER" not in detailed_u:
        if "INTERNAL" in detailed_u:
            return None
        return "income:other", "Other income"
    return None


def should_exclude_spend(primary: str | None, detailed: str | None) -> bool:
    """Card payoffs, EWA, and all Plaid LOAN_PAYMENTS are not itemized spend."""
    detailed_u = (detailed or "").upper()
    primary_u = (primary or "").upper()
    if "CREDIT_CARD_PAYMENT" in detailed_u:
        return True
    if primary_u == "LOAN_PAYMENTS" or detailed_u.startswith("LOAN_PAYMENTS"):
        return True
    return False


def is_credit_card_payment(primary: str | None, detailed: str | None) -> bool:
    detailed_u = (detailed or "").upper()
    return "CREDIT_CARD_PAYMENT" in detailed_u


def counts_as_depository_spend(primary: str | None, detailed: str | None) -> bool:
    """
    Outflows on checking/savings that represent real household spend.
    Credit-card payments count (they proxy card spend); EWA / other loans do not.
    Investment transfers (Robinhood) are excluded elsewhere as transfers.
    """
    detailed_u = (detailed or "").upper()
    primary_u = (primary or "").upper()
    if is_credit_card_payment(primary, detailed):
        return True
    if primary_u == "LOAN_PAYMENTS" or detailed_u.startswith("LOAN_PAYMENTS"):
        return False
    return True


def should_exclude_income_account(account_type: str | None) -> bool:
    """Credits on credit/loan accounts are payments/refunds, not income."""
    acct = (account_type or "").strip().lower()
    return acct in {"credit", "loan"}


def is_brokerage_contribution(primary: str | None, detailed: str | None, txn_like: Any = None) -> bool:
    """Checking → brokerage/retirement funding (net-zero within total assets)."""
    detailed_u = (detailed or "").upper()
    if "INVESTMENT_AND_RETIREMENT" in detailed_u:
        return True
    blob = _name_blob(txn_like) if txn_like is not None else ""
    return "robinhood" in blob
