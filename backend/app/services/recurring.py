"""Detect recurring payments / subscriptions from synced transactions.

Groups outflows by merchant, looks for similar amounts on a regular cadence
(weekly → yearly), and returns Rocket Money–style subscription streams.
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.models import Account, Transaction
from app.services.account_buckets import is_counted
from app.services.forecast.categories import (
    INTERNAL_TRANSFER_DETAILED,
    is_credit_card_payment,
    should_exclude_spend,
)

# Look back far enough for annual streams; monthly needs ~3 hits.
LOOKBACK_DAYS = 540
MIN_AMOUNT = Decimal("2.00")
AMOUNT_TOLERANCE = 0.12  # ±12% of median within a cluster (subscriptions are sticky)
MIN_OCCURRENCES = 2
MATURE_OCCURRENCES = 3
# Max relative spread (max-min)/median for a "fixed" subscription amount.
FIXED_AMOUNT_SPREAD = 0.08

FREQUENCY_SPECS: list[tuple[str, str, int, int, float]] = [
    # id, label, min_days, max_days, months_per_cycle (for monthly cost)
    ("weekly", "Weekly", 5, 9, 7 / 30.44),
    ("biweekly", "Every 2 weeks", 11, 17, 14 / 30.44),
    ("monthly", "Monthly", 26, 35, 1.0),
    ("bimonthly", "Every 2 months", 55, 70, 2.0),
    ("quarterly", "Quarterly", 80, 100, 3.0),
    ("semiannual", "Twice a year", 160, 200, 6.0),
    ("annual", "Yearly", 340, 390, 12.0),
]

# PFC detailed codes that are almost always subscriptions / bills.
SUBSCRIPTIONISH_DETAILED = {
    "ENTERTAINMENT_TV_AND_MOVIES",
    "ENTERTAINMENT_MUSIC_AND_AUDIO",
    "RENT_AND_UTILITIES_TELEPHONE",
    "RENT_AND_UTILITIES_INTERNET_AND_CABLE",
    "RENT_AND_UTILITIES_GAS_AND_ELECTRICITY",
    "RENT_AND_UTILITIES_WATER",
    "RENT_AND_UTILITIES_SEWAGE_AND_WASTE_MANAGEMENT",
    "RENT_AND_UTILITIES_OTHER_UTILITIES",
    "RENT_AND_UTILITIES_RENT",
    "GENERAL_SERVICES_INSURANCE",
    "GENERAL_SERVICES_ACCOUNTING_AND_FINANCIAL_PLANNING",
    "LOAN_PAYMENTS_MORTGAGE_PAYMENT",
    "LOAN_PAYMENTS_CAR_PAYMENT",
    "LOAN_PAYMENTS_STUDENT_LOAN_PAYMENT",
    "LOAN_PAYMENTS_PERSONAL_LOAN_PAYMENT",
}

# Everyday variable spend — only keep if amount is nearly fixed (memberships rare here).
VARIABLE_SPEND_DETAILED_PREFIXES = (
    "FOOD_AND_DRINK_",
    "TRANSPORTATION_",
    "TRAVEL_",
    "GENERAL_MERCHANDISE_",
    "PERSONAL_CARE_",
    "HOME_IMPROVEMENT_",
    "MEDICAL_",
)

VARIABLE_SPEND_PRIMARY = {
    "FOOD_AND_DRINK",
    "TRANSPORTATION",
    "TRAVEL",
    "GENERAL_MERCHANDISE",
}

# Merchant / description hints that look like real subscriptions or bills.
SUBSCRIPTION_NAME_HINTS = (
    "netflix",
    "hulu",
    "disney",
    "spotify",
    "apple.com/bill",
    "apple tv",
    "icloud",
    "hbo",
    "hbomax",
    "max.com",
    "paramount",
    "peacock",
    "youtube premium",
    "youtube tv",
    "crunchyroll",
    "xbox",
    "playstation",
    "nintendo",
    "classpass",
    "cursor",
    "openai",
    "chatgpt",
    "anthropic",
    "github",
    "adobe",
    "dropbox",
    "notion",
    "slack",
    "zoom.us",
    "microsoft*xbox",
    "microsoft 365",
    "office 365",
    "amazon prime",
    "amzn.com",
    "amzn.com/bill",
    "prime video",
    "audible",
    "kindle unlimited",
    "nytimes",
    "new york times",
    "wsj",
    "washington post",
    "patreon",
    "onlyfans",
    "twitch",
    "fitness",
    "gym ",
    " planet fitness",
    "equinox",
    "orange theory",
    "class pass",
    "scissors",
    "membership",
    "subscription",
    "insurance",
    "lemonade",
    "state farm",
    "geico",
    "progressive",
    "allstate",
    "at&t",
    "att ",
    "verizon",
    "t-mobile",
    "tmobile",
    "comcast",
    "xfinity",
    "spectrum",
    "cox ",
    "rhythm energy",
    "txu ",
    "reliant",
    "electric",
    "utility",
    "utilities",
    "internet",
    "wireless",
    "rent",
    "cortland",
    "apartment",
    "mortgage",
    "loan payment",
)

# Noise merchants / prefixes we never treat as subscriptions.
EXCLUDE_NAME_HINTS = (
    "atm ",
    "atm-",
    "atmfee",
    "withdrawal",
    "deposit",
    "transfer",
    "zelle",
    "venmo",
    "cash app",
    "cashapp",
    "apple cash",
    "credit card payment",
    "payment thank you",
    "autopay payment",
    "ach pmt",
    "check ",
    "chk ",
    "payroll",
    "direct dep",
    "interest",
    "dividend",
    "uber eats",
    "uber trip",
    "uber *trip",
    "doordash",
    "grubhub",
    "whole foods",
    "costco gas",
    "shell",
    "exxon",
    "chevron",
    "quiktrip",
    "starbucks",
    "chipotle",
    "mcdonald",
    "driving range",
    "golf course",
    "golf ranch",
)

# Strip store numbers / trailing noise when normalizing merchant keys.
_PREFIX_RE = re.compile(
    r"^(web pmts?|ach|pos|debit|visa|mastercard|pending|help\.|www\.)\s+",
    re.I,
)
_NOISE_RE = re.compile(
    r"\b(#?\d{3,}|\d{5,}|"
    r"store|st#|loc|location|"
    r"inc|llc|ltd|co|corp|corporation|"
    r"recurring|internet payment|"
    r"usa|us)\b",
    re.I,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_SPACE_RE = re.compile(r"\s+")
_STAR_MASK_RE = re.compile(r"\*+")


@dataclass
class _TxnView:
    id: int
    account_id: int
    amount: Decimal
    date: date
    name: str | None
    merchant_name: str | None
    currency: str | None
    primary: str | None
    detailed: str | None
    category_label: str | None


def _pfc(txn: Transaction) -> tuple[str | None, str | None]:
    pfc = txn.personal_finance_category or {}
    if isinstance(pfc, dict):
        return pfc.get("primary"), pfc.get("detailed")
    return None, None


def _category_label(txn: Transaction, primary: str | None, detailed: str | None) -> str | None:
    if detailed:
        parts = detailed.split("_")
        if primary and detailed.startswith(primary + "_"):
            parts = detailed[len(primary) + 1 :].split("_")
        return " ".join(p.capitalize() for p in parts if p)
    if primary:
        return primary.replace("_", " ").title()
    if txn.category and isinstance(txn.category, list) and txn.category:
        return str(txn.category[0])
    return None


def normalize_merchant_key(merchant_name: str | None, name: str | None) -> str:
    raw = (merchant_name or name or "").strip().lower()
    if not raw:
        return ""
    raw = _PREFIX_RE.sub("", raw)
    raw = _STAR_MASK_RE.sub(" ", raw)
    raw = _NOISE_RE.sub(" ", raw)
    raw = _NON_ALNUM_RE.sub(" ", raw)
    raw = _SPACE_RE.sub(" ", raw).strip()
    # Collapse known aliases
    if "hbo" in raw or "hbomax" in raw:
        return "hbo max"
    if raw.startswith("rhythm") or "rhythm energy" in raw:
        return "rhythm energy"
    if "cortland" in raw:
        return "cortland"
    if "classpass" in raw or "class pass" in raw:
        return "classpass"
    if "crunchyroll" in raw:
        return "crunchyroll"
    if "xbox" in raw:
        return "xbox game pass"
    if "spotify" in raw:
        return "spotify"
    if "netflix" in raw:
        return "netflix"
    if "scissors" in raw and "scotch" in raw:
        return "scissors and scotch"
    if "trophy fitness" in raw:
        return "trophy fitness"
    if "lemonade" in raw:
        return "lemonade"
    if "state farm" in raw:
        return "state farm"
    if raw in {"at t", "att"} or raw.startswith("at t ") or "at&t" in (merchant_name or "").lower():
        return "att"
    return raw[:80]


def display_name(merchant_name: str | None, name: str | None) -> str:
    if merchant_name and merchant_name.strip():
        cleaned = _STAR_MASK_RE.sub("", merchant_name).strip(" -*")
        cleaned = re.sub(r"^help\.", "", cleaned, flags=re.I).strip()
        if cleaned:
            return cleaned[:80]
    if name and name.strip():
        cleaned = _SPACE_RE.sub(" ", name.strip())
        cleaned = re.sub(r"^help\.", "", cleaned, flags=re.I).strip()
        return cleaned[:80]
    return "Unknown"


def _name_matches(blob: str, hints: tuple[str, ...]) -> bool:
    return any(h in blob for h in hints)


def _is_variable_spend(primary: str | None, detailed: str | None) -> bool:
    detailed_u = (detailed or "").upper()
    primary_u = (primary or "").upper()
    if detailed_u in SUBSCRIPTIONISH_DETAILED:
        return False
    if any(detailed_u.startswith(p) for p in VARIABLE_SPEND_DETAILED_PREFIXES):
        return True
    return primary_u in VARIABLE_SPEND_PRIMARY


def _amount_spread(amounts: list[float]) -> float:
    if not amounts:
        return 1.0
    med = statistics.median(amounts)
    if med <= 0:
        return 1.0
    return (max(amounts) - min(amounts)) / med


def _looks_like_subscription(
    *,
    group: list[_TxnView],
    freq_id: str,
    early: bool,
) -> bool:
    """Rocket Money–style gate: bills & memberships, not grocery/gas habits."""
    blob = " ".join(
        f"{v.merchant_name or ''} {v.name or ''}".lower() for v in group
    )
    if _name_matches(blob, EXCLUDE_NAME_HINTS) and not _name_matches(
        blob, SUBSCRIPTION_NAME_HINTS
    ):
        # Explicit exclude unless a stronger subscription hint also matches
        # (e.g. "Amazon" alone is noisy; "Amazon Prime" is kept via hints)
        if not any(
            h in blob
            for h in (
                "prime",
                "subscription",
                "membership",
                "insurance",
                "netflix",
                "spotify",
            )
        ):
            return False

    amounts = [float(v.amount) for v in group]
    spread = _amount_spread(amounts)
    fixed = spread <= FIXED_AMOUNT_SPREAD
    near_fixed = spread <= AMOUNT_TOLERANCE

    subscriptionish = any(
        (v.detailed or "").upper() in SUBSCRIPTIONISH_DETAILED for v in group
    ) or _name_matches(blob, SUBSCRIPTION_NAME_HINTS)

    variable = any(_is_variable_spend(v.primary, v.detailed) for v in group)

    if early:
        # Single hit: only surface when the merchant name itself looks like a sub/bill
        return _name_matches(blob, SUBSCRIPTION_NAME_HINTS)

    # Weekly coffee / biweekly rides are habits, not subscriptions
    if freq_id in {"weekly", "biweekly"}:
        return subscriptionish and fixed and len(group) >= MATURE_OCCURRENCES

    if subscriptionish and near_fixed:
        return True

    # Gyms / software often land in GENERAL_SERVICES or vague categories —
    # keep when the amount is sticky and cadence is clear.
    if fixed and len(group) >= MATURE_OCCURRENCES and not variable:
        return True

    # Variable merchants only if amount is essentially identical (rare membership)
    if variable:
        return fixed and len(group) >= MATURE_OCCURRENCES and subscriptionish

    return near_fixed and len(group) >= MATURE_OCCURRENCES


def _should_skip(txn: Transaction, acct_type: str | None) -> bool:
    if txn.pending:
        return True
    amount = Decimal(str(txn.amount or 0))
    if amount < MIN_AMOUNT:
        return True  # inflows or tiny noise
    if acct_type in {"investment", "loan", "brokerage"}:
        return True

    primary, detailed = _pfc(txn)
    detailed_u = (detailed or "").upper()
    primary_u = (primary or "").upper()

    if is_credit_card_payment(primary, detailed):
        return True
    # Exclude card payoffs / generic loan payments, but keep named installment loans
    # (mortgage, car, student) via the subscriptionish allowlist.
    if should_exclude_spend(primary, detailed) and detailed_u not in SUBSCRIPTIONISH_DETAILED:
        return True
    if detailed_u in INTERNAL_TRANSFER_DETAILED or detailed_u.startswith("TRANSFER_"):
        return True
    if primary_u in {"TRANSFER_IN", "TRANSFER_OUT", "INCOME"}:
        return True

    blob = f"{txn.name or ''} {txn.merchant_name or ''}".lower()
    if any(h in blob for h in EXCLUDE_NAME_HINTS):
        return True
    return False


def _classify_frequency(median_interval: float) -> tuple[str, str, float] | None:
    for fid, label, lo, hi, months in FREQUENCY_SPECS:
        if lo <= median_interval <= hi:
            return fid, label, months
    return None


def _amount_cluster_key(amount: Decimal, median: Decimal) -> str:
    """Bucket amounts near the cluster median so variable bills still group."""
    if median <= 0:
        return f"{float(amount):.2f}"
    # Round to nearest ~5% of median for grouping stability within merchant
    step = max(float(median) * 0.05, 0.5)
    bucket = round(float(amount) / step) * step
    return f"{bucket:.2f}"


def _next_expected(last: date, freq_id: str) -> date:
    deltas = {
        "weekly": 7,
        "biweekly": 14,
        "monthly": 30,
        "bimonthly": 61,
        "quarterly": 91,
        "semiannual": 182,
        "annual": 365,
    }
    return last + timedelta(days=deltas.get(freq_id, 30))


def _status(last: date, freq_id: str, today: date) -> str:
    """active if last charge within ~1.6× expected cycle; else cancelled."""
    next_due = _next_expected(last, freq_id)
    grace = {
        "weekly": 10,
        "biweekly": 14,
        "monthly": 20,
        "bimonthly": 30,
        "quarterly": 35,
        "semiannual": 45,
        "annual": 60,
    }.get(freq_id, 20)
    if today <= next_due + timedelta(days=grace):
        return "active"
    return "cancelled"


def _confidence(
    count: int,
    freq_id: str,
    intervals: list[float],
    amounts: list[Decimal],
    subscriptionish: bool,
) -> str:
    if not intervals or not amounts:
        return "low"
    med = statistics.median(intervals)
    # Interval consistency
    spread = max(intervals) - min(intervals)
    amt_med = float(statistics.median([float(a) for a in amounts]))
    amt_spread = max(float(a) for a in amounts) - min(float(a) for a in amounts)
    amt_ok = amt_med == 0 or (amt_spread / amt_med) <= AMOUNT_TOLERANCE * 2
    interval_ok = spread <= max(med * 0.35, 4)

    if count >= MATURE_OCCURRENCES and interval_ok and amt_ok:
        return "high"
    if subscriptionish and count >= MIN_OCCURRENCES and interval_ok:
        return "high"
    if count >= MATURE_OCCURRENCES or (subscriptionish and interval_ok):
        return "medium"
    if freq_id == "annual" and count >= 2 and interval_ok:
        return "medium"
    return "low"


def detect_recurring(user_id: int, as_of: date | None = None) -> dict[str, Any]:
    today = as_of or date.today()
    start = today - timedelta(days=LOOKBACK_DAYS)

    accounts = {
        a.id: a
        for a in Account.query.filter_by(user_id=user_id, is_active=True).all()
        if is_counted(a)
    }

    raw_txns = (
        Transaction.query.filter(
            Transaction.user_id == user_id,
            Transaction.date >= start,
            Transaction.date <= today,
            Transaction.pending.is_(False),
        )
        .order_by(Transaction.date.asc(), Transaction.id.asc())
        .all()
    )

    views: list[_TxnView] = []
    for txn in raw_txns:
        acct = accounts.get(txn.account_id)
        if not acct:
            continue
        acct_type = acct.type
        if _should_skip(txn, acct_type):
            continue
        primary, detailed = _pfc(txn)
        views.append(
            _TxnView(
                id=txn.id,
                account_id=txn.account_id,
                amount=Decimal(str(txn.amount)),
                date=txn.date,
                name=txn.name,
                merchant_name=txn.merchant_name,
                currency=txn.iso_currency_code or "USD",
                primary=primary,
                detailed=detailed,
                category_label=_category_label(txn, primary, detailed),
            )
        )

    # merchant_key → list of views
    by_merchant: dict[str, list[_TxnView]] = defaultdict(list)
    for v in views:
        key = normalize_merchant_key(v.merchant_name, v.name)
        if len(key) < 2:
            continue
        by_merchant[key].append(v)

    streams: list[dict[str, Any]] = []

    for merchant_key, group in by_merchant.items():
        if len(group) < MIN_OCCURRENCES:
            # Single hit of a known subscription category → early detection
            if len(group) == 1:
                v = group[0]
                if not _looks_like_subscription(
                    group=group, freq_id="monthly", early=True
                ):
                    continue
                streams.append(
                    _stream_payload(
                        merchant_key=merchant_key,
                        group=group,
                        freq_id="monthly",
                        freq_label="Monthly",
                        months_per=1.0,
                        median_interval=30.0,
                        today=today,
                        early=True,
                    )
                )
            continue

        # Sub-cluster by similar amount (Netflix $15.99 vs a one-off $48)
        sorted_amts = sorted(float(v.amount) for v in group)
        overall_median = Decimal(str(statistics.median(sorted_amts)))

        buckets: dict[str, list[_TxnView]] = defaultdict(list)
        for v in group:
            # Relative to overall median first; refine per bucket below
            buckets[_amount_cluster_key(v.amount, overall_median)].append(v)

        # Merge buckets whose medians are within tolerance of each other
        merged = _merge_amount_buckets(buckets)

        for cluster in merged:
            if len(cluster) < MIN_OCCURRENCES:
                if len(cluster) == 1 and _looks_like_subscription(
                    group=cluster, freq_id="monthly", early=True
                ):
                    streams.append(
                        _stream_payload(
                            merchant_key=merchant_key,
                            group=cluster,
                            freq_id="monthly",
                            freq_label="Monthly",
                            months_per=1.0,
                            median_interval=30.0,
                            today=today,
                            early=True,
                        )
                    )
                continue

            cluster_sorted = sorted(cluster, key=lambda x: (x.date, x.id))
            # Dedupe same-day charges (keep one) — double posts aren't cadence
            deduped: list[_TxnView] = []
            for v in cluster_sorted:
                if deduped and deduped[-1].date == v.date:
                    # Prefer keeping the one closer to cluster median later; for now keep first
                    continue
                deduped.append(v)
            if len(deduped) < MIN_OCCURRENCES:
                continue

            intervals = [
                float((deduped[i].date - deduped[i - 1].date).days)
                for i in range(1, len(deduped))
            ]
            if not intervals:
                continue
            med_interval = statistics.median(intervals)
            classified = _classify_frequency(med_interval)
            if not classified:
                # Irregular — skip unless subscriptionish PFC with ~monthly-ish gaps
                detailed_u = (deduped[-1].detailed or "").upper()
                blob = f"{deduped[-1].merchant_name or ''} {deduped[-1].name or ''}".lower()
                if (
                    detailed_u in SUBSCRIPTIONISH_DETAILED
                    or _name_matches(blob, SUBSCRIPTION_NAME_HINTS)
                ) and 20 <= med_interval <= 45:
                    classified = ("monthly", "Monthly", 1.0)
                else:
                    continue

            freq_id, freq_label, months_per = classified

            # Amount consistency check
            amounts = [v.amount for v in deduped]
            amt_med = float(statistics.median([float(a) for a in amounts]))
            if amt_med > 0:
                outliers = [
                    a
                    for a in amounts
                    if abs(float(a) - amt_med) / amt_med > AMOUNT_TOLERANCE * 1.5
                ]
                # If more than half are outliers, cadence is coincidence
                if len(outliers) > len(amounts) / 2:
                    continue

            if not _looks_like_subscription(
                group=deduped, freq_id=freq_id, early=False
            ):
                continue

            streams.append(
                _stream_payload(
                    merchant_key=merchant_key,
                    group=deduped,
                    freq_id=freq_id,
                    freq_label=freq_label,
                    months_per=months_per,
                    median_interval=float(med_interval),
                    today=today,
                    early=False,
                )
            )

    streams = _dedupe_streams(streams)

    # Sort: active first, then by monthly cost desc
    streams.sort(
        key=lambda s: (
            0 if s["status"] == "active" else 1,
            -s["monthly_cost"],
            s["name"].lower(),
        )
    )

    active = [s for s in streams if s["status"] == "active"]
    monthly_total = round(sum(s["monthly_cost"] for s in active), 2)
    annual_total = round(monthly_total * 12, 2)

    return {
        "as_of": today.isoformat(),
        "lookback_days": LOOKBACK_DAYS,
        "summary": {
            "active_count": len(active),
            "cancelled_count": len(streams) - len(active),
            "monthly_total": monthly_total,
            "annual_total": annual_total,
        },
        "subscriptions": streams,
    }


def _merge_amount_buckets(
    buckets: dict[str, list[_TxnView]],
) -> list[list[_TxnView]]:
    """Merge amount buckets whose medians sit within AMOUNT_TOLERANCE."""
    items: list[tuple[float, list[_TxnView]]] = []
    for group in buckets.values():
        med = float(statistics.median([float(v.amount) for v in group]))
        items.append((med, group))
    items.sort(key=lambda x: x[0])

    merged: list[list[_TxnView]] = []
    for med, group in items:
        if not merged:
            merged.append(list(group))
            continue
        prev = merged[-1]
        prev_med = float(statistics.median([float(v.amount) for v in prev]))
        denom = max(prev_med, med, 0.01)
        if abs(prev_med - med) / denom <= AMOUNT_TOLERANCE:
            prev.extend(group)
        else:
            merged.append(list(group))
    return merged


def _dedupe_streams(streams: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop early/noisy duplicates when a stronger stream exists for the merchant."""
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in streams:
        by_key[s["merchant_key"]].append(s)

    kept: list[dict[str, Any]] = []
    for group in by_key.values():
        mature = [s for s in group if not s.get("is_early_detection")]
        early = [s for s in group if s.get("is_early_detection")]
        if mature:
            # Keep distinct amount/frequency clusters; drop early shadows
            kept.extend(mature)
            continue
        # Only early detections — keep the newest / highest amount one
        early.sort(key=lambda s: (s["last_date"], s["average_amount"]), reverse=True)
        kept.append(early[0])
    return kept


def _stream_payload(
    *,
    merchant_key: str,
    group: list[_TxnView],
    freq_id: str,
    freq_label: str,
    months_per: float,
    median_interval: float,
    today: date,
    early: bool,
) -> dict[str, Any]:
    ordered = sorted(group, key=lambda x: (x.date, x.id))
    amounts = [float(v.amount) for v in ordered]
    avg_amount = round(statistics.mean(amounts), 2)
    last_amount = round(amounts[-1], 2)
    last_date = ordered[-1].date
    first_date = ordered[0].date

    intervals = [
        float((ordered[i].date - ordered[i - 1].date).days)
        for i in range(1, len(ordered))
    ]
    subscriptionish = any(
        (v.detailed or "").upper() in SUBSCRIPTIONISH_DETAILED for v in ordered
    )
    status = "active" if early else _status(last_date, freq_id, today)
    if early:
        # Still mark cancelled if the single charge is very old
        if (today - last_date).days > 60:
            status = "cancelled"

    confidence = (
        "low"
        if early
        else _confidence(
            len(ordered),
            freq_id,
            intervals or [median_interval],
            [v.amount for v in ordered],
            subscriptionish,
        )
    )

    monthly_cost = round(avg_amount / months_per, 2) if months_per else avg_amount
    name = display_name(ordered[-1].merchant_name, ordered[-1].name)
    # Prefer the most common display name in the cluster
    names = [display_name(v.merchant_name, v.name) for v in ordered]
    name = max(set(names), key=names.count)

    labels = [v.category_label for v in ordered if v.category_label]
    category = max(set(labels), key=labels.count) if labels else None

    next_date = _next_expected(last_date, freq_id) if status == "active" else None

    return {
        "id": f"{merchant_key}:{freq_id}:{round(avg_amount, 2)}",
        "name": name,
        "merchant_key": merchant_key,
        "average_amount": avg_amount,
        "last_amount": last_amount,
        "currency": ordered[-1].currency or "USD",
        "frequency": freq_id,
        "frequency_label": freq_label,
        "monthly_cost": monthly_cost,
        "occurrence_count": len(ordered),
        "first_date": first_date.isoformat(),
        "last_date": last_date.isoformat(),
        "next_expected_date": next_date.isoformat() if next_date else None,
        "status": status,
        "confidence": confidence,
        "is_early_detection": early,
        "category": category,
        "account_ids": sorted({v.account_id for v in ordered}),
        "transactions": [
            {
                "id": v.id,
                "date": v.date.isoformat(),
                "amount": round(float(v.amount), 2),
                "name": v.name,
                "merchant_name": v.merchant_name,
                "account_id": v.account_id,
            }
            for v in ordered
        ],
    }
