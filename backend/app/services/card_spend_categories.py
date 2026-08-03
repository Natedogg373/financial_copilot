"""Map Plaid PFC categories into card-optimizer spend buckets."""

from __future__ import annotations

import re
from typing import Any

from app.services.forecast.categories import (
    DINING_NAME_HINTS,
    GROCERY_NAME_HINTS,
    INTERNAL_TRANSFER_DETAILED,
    should_exclude_spend,
)

EVERYTHING_ELSE_ID = "all_other"
RENT_ID = "_rent"  # tracked separately; not a rewards category

# Detailed PFC → optimizer category id
DETAILED_TO_CSO: dict[str, str] = {
    "FOOD_AND_DRINK_GROCERIES": "groceries",
    "GENERAL_MERCHANDISE_SUPERSTORES": "groceries",
    "FOOD_AND_DRINK_RESTAURANT": "dining",
    "FOOD_AND_DRINK_FAST_FOOD": "dining",
    "FOOD_AND_DRINK_COFFEE": "dining",
    "FOOD_AND_DRINK_BEER_WINE_AND_LIQUOR": "dining",
    "FOOD_AND_DRINK_VENDING_MACHINES": "dining",
    "TRANSPORTATION_GAS": "gas",
    "TRANSPORTATION_PUBLIC_TRANSIT": "transit",
    "TRANSPORTATION_TAXIS_AND_RIDE_SHARES": "transit",
    "TRANSPORTATION_PARKING": "transit",
    "TRANSPORTATION_TOLLS": "transit",
    "TRANSPORTATION_BIKES_AND_SCOOTERS": "transit",
    "TRAVEL_FLIGHTS": "airfare",
    "TRAVEL_AIRLINES_AND_AVIATION_SERVICES": "airfare",
    "TRAVEL_LODGING": "hotels",
    "TRAVEL_HOTELS_AND_MOTELS": "hotels",
    "TRAVEL_CAR_AND_RENTAL": "rental_cars",
    "TRAVEL_RENTAL_CARS": "rental_cars",
    "ENTERTAINMENT_TV_AND_MOVIES": "streaming",
    "ENTERTAINMENT_MUSIC_AND_AUDIO": "streaming",
    "ENTERTAINMENT_SPORTING_EVENTS_AMUSEMENT_PARKS_AND_MUSEUMS": "entertainment",
    "ENTERTAINMENT_CASINOS_AND_GAMBLING": "entertainment",
    "ENTERTAINMENT_OTHER_ENTERTAINMENT": "entertainment",
    "GENERAL_MERCHANDISE_PHARMACIES_AND_SUPPLEMENTS": "drugstores",
    "PERSONAL_CARE_PHARMACIES_AND_SUPPLEMENTS": "drugstores",
    "GENERAL_MERCHANDISE_ONLINE_MARKETPLACES": "online_shopping_other",
    "RENT_AND_UTILITIES_RENT": RENT_ID,
}

PRIMARY_TO_CSO: dict[str, str] = {
    "FOOD_AND_DRINK": "dining",
    "TRAVEL": "travel",
    "ENTERTAINMENT": "entertainment",
    "TRANSPORTATION": "transit",
}

GAS_NAME_HINTS = (
    "shell",
    "exxon",
    "mobil",
    "chevron",
    "bp ",
    "bp#",
    "texaco",
    "sunoco",
    "valero",
    "marathon",
    "circle k",
    "wawa",
    "sheetz",
    "qt ",
    "quiktrip",
    "gas station",
    "fuel",
)

STREAMING_NAME_HINTS = (
    "netflix",
    "hulu",
    "disney+",
    "disney plus",
    "spotify",
    "apple tv",
    "hbo",
    "max.com",
    "paramount+",
    "peacock",
    "youtube premium",
    "amazon prime video",
)

AMAZON_NAME_HINTS = (
    "amazon",
    "amzn",
    "prime video",
    "whole foods",  # often Amazon-linked; still groceries if PFC says so
)

DRUGSTORE_NAME_HINTS = (
    "cvs",
    "walgreens",
    "rite aid",
    "duane reade",
)

RENT_NAME_HINTS = (
    "rent payment",
    "monthly rent",
    "landlord",
    "property management",
    "property mgmt",
    "apartment rent",
    "lease payment",
    "housing payment",
    "bilt rent",
)


def _name_blob(txn_like: Any) -> str:
    parts = [
        getattr(txn_like, "name", None) or "",
        getattr(txn_like, "merchant_name", None) or "",
    ]
    if isinstance(txn_like, dict):
        parts = [txn_like.get("name") or "", txn_like.get("merchant_name") or ""]
    return " ".join(parts).lower()


def _pfc(txn_like: Any) -> tuple[str | None, str | None]:
    if isinstance(txn_like, dict):
        pfc = txn_like.get("personal_finance_category") or {}
    else:
        pfc = getattr(txn_like, "personal_finance_category", None) or {}
    if not isinstance(pfc, dict):
        return None, None
    return pfc.get("primary"), pfc.get("detailed")


def map_card_spend_category(txn_like: Any) -> str:
    """
    Return a CSO spend category id for a transaction.
    Non-bonus spend (rent, medical, etc.) maps to all_other.
    """
    primary, detailed = _pfc(txn_like)
    detailed_u = (detailed or "").upper()
    primary_u = (primary or "").upper()
    blob = _name_blob(txn_like)

    if should_exclude_spend(primary, detailed):
        return EVERYTHING_ELSE_ID

    # Rent before transfer exclusions — rent is often an ACH/transfer debit.
    if detailed_u == "RENT_AND_UTILITIES_RENT":
        return RENT_ID
    if any(h in blob for h in RENT_NAME_HINTS):
        return RENT_ID
    if re.search(r"(^|[^a-z])rent([^a-z]|$)", blob) and primary_u in {
        "RENT_AND_UTILITIES",
        "TRANSFER_OUT",
        "TRANSFER_IN",
        "GENERAL_SERVICES",
    }:
        return RENT_ID

    if detailed_u in INTERNAL_TRANSFER_DETAILED:
        return EVERYTHING_ELSE_ID
    if primary_u in {"TRANSFER_IN", "TRANSFER_OUT", "INCOME", "LOAN_PAYMENTS"}:
        return EVERYTHING_ELSE_ID

    # Merchant heuristics first for ambiguous merchandise / online
    if any(h in blob for h in AMAZON_NAME_HINTS) and "whole foods" not in blob:
        if detailed_u in DETAILED_TO_CSO and DETAILED_TO_CSO[detailed_u] in {
            "groceries",
            "dining",
            "streaming",
        }:
            pass  # keep PFC dining/groceries/streaming
        else:
            return "amazon_prime"

    if detailed_u in DETAILED_TO_CSO:
        return DETAILED_TO_CSO[detailed_u]

    if any(h in blob for h in GROCERY_NAME_HINTS):
        return "groceries"
    if any(h in blob for h in DINING_NAME_HINTS):
        return "dining"
    if any(h in blob for h in GAS_NAME_HINTS):
        return "gas"
    if any(h in blob for h in STREAMING_NAME_HINTS):
        return "streaming"
    if any(h in blob for h in DRUGSTORE_NAME_HINTS):
        return "drugstores"

    if primary_u in PRIMARY_TO_CSO:
        return PRIMARY_TO_CSO[primary_u]

    return EVERYTHING_ELSE_ID


def should_count_for_card_spend(txn_like: Any, account_type: str | None) -> bool:
    """Credit charges preferred; skip pending, income, transfers, CC payments."""
    if isinstance(txn_like, dict):
        pending = bool(txn_like.get("pending"))
        amount = txn_like.get("amount")
        primary, detailed = _pfc(txn_like)
    else:
        pending = bool(getattr(txn_like, "pending", False))
        amount = getattr(txn_like, "amount", None)
        primary, detailed = _pfc(txn_like)

    if pending:
        return False
    try:
        if amount is None or float(amount) <= 0:
            return False
    except (TypeError, ValueError):
        return False

    if should_exclude_spend(primary, detailed):
        return False

    # Allow rent through even when Plaid tags it as a transfer.
    if map_card_spend_category(txn_like) == RENT_ID:
        acct = (account_type or "").strip().lower()
        return acct in {"credit", "depository", ""}

    detailed_u = (detailed or "").upper()
    primary_u = (primary or "").upper()
    if detailed_u in INTERNAL_TRANSFER_DETAILED:
        return False
    if primary_u in {"TRANSFER_IN", "TRANSFER_OUT", "INCOME"}:
        return False

    acct = (account_type or "").strip().lower()
    # Prefer credit-card charges to avoid double-counting checking + card.
    if acct == "credit":
        return True
    if acct in {"loan", "investment"}:
        return False
    # Depository direct spend (not CC payment) still counts
    return True
