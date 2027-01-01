"""Match Plaid credit accounts to catalog cards by name."""

from __future__ import annotations

import re

from app.models import Account, PlaidItem
from app.services.account_buckets import is_counted
from app.services.card_catalog import load_card_catalog

_STRIP_RE = re.compile(
    r"\b(credit\s*card|card|visa|mastercard|amex|american\s*express)\b",
    re.I,
)
_ACCOUNT_STRIP_RE = re.compile(
    r"\b(credit\s*card|card|visa|mastercard|amex|american\s*express|"
    r"rewards?|world\s*elite|signature)\b",
    re.I,
)
_NON_ALNUM = re.compile(r"[^a-z0-9\s]+")
_WS = re.compile(r"\s+")

PROVIDER_ALIASES: dict[str, set[str]] = {
    "capital one": {"capital one", "capitalone"},
    "chase": {"chase", "jp morgan", "jpmorgan"},
    "american express": {"american express", "amex"},
    "citi": {"citi", "citibank"},
    "discover": {"discover"},
    "bank of america": {"bank of america", "bofa", "boa"},
    "wells fargo": {"wells fargo", "wellsfargo"},
    "u.s. bank": {"u.s. bank", "us bank", "usbank"},
    "usaa": {"usaa"},
    "navy federal": {"navy federal", "nfcu"},
    "barclays": {"barclays", "barclaycard"},
}


def normalize(text: str | None, *, account: bool = False) -> str:
    if not text:
        return ""
    s = text.lower().strip()
    s = (_ACCOUNT_STRIP_RE if account else _STRIP_RE).sub(" ", s)
    s = _NON_ALNUM.sub(" ", s)
    s = _WS.sub(" ", s).strip()
    return s


def _provider_family(name: str) -> str | None:
    n = normalize(name)
    for family, aliases in PROVIDER_ALIASES.items():
        for alias in aliases:
            if alias in n or n in alias:
                return family
    parts = n.split()
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    return " ".join(parts[:2])


def _same_issuer(institution: str | None, provider: str) -> bool:
    inst_fam = _provider_family(institution or "")
    prov_fam = _provider_family(provider)
    if not inst_fam or not prov_fam:
        return True
    return inst_fam == prov_fam or inst_fam in prov_fam or prov_fam in inst_fam


def _short_name(card: dict) -> str:
    card_norm = normalize(card["name"])
    provider_norm = normalize(card["provider"])
    if provider_norm and card_norm.startswith(provider_norm):
        return card_norm[len(provider_norm) :].strip()
    return card_norm


def _contains_as_words(hay: str, needle: str) -> bool:
    if not hay or not needle:
        return False
    if needle == hay:
        return True
    pattern = rf"(?:^|\s){re.escape(needle)}(?:\s|$)"
    return re.search(pattern, hay) is not None


def match_account_to_catalog(
    account_name: str | None,
    official_name: str | None,
    institution_name: str | None,
    catalog: list[dict],
) -> dict:
    """
    Longest product-name match wins. Bare stems that are prefixes of longer
    catalog names (e.g. \"Venture\" vs \"Venture X\") stay ambiguous.
    """
    haystacks = []
    for part in (official_name, account_name, f"{account_name or ''} {official_name or ''}"):
        n = normalize(part, account=True)
        if n and n not in haystacks:
            haystacks.append(n)
    if not haystacks:
        return {"matched_card_id": None, "confidence": "none", "candidates": []}

    # Collect (needle_len, card) where needle is word-contained in some hay
    hits: list[tuple[int, str, dict]] = []
    for card in catalog:
        if not _same_issuer(institution_name, card["provider"]):
            continue
        card_norm = normalize(card["name"])
        short = _short_name(card)
        needles = {card_norm, short}
        # "Discover it Cash Back" → also try "cash back" and family stem "discover it"
        if short.startswith("it "):
            needles.add(short[3:].strip())
            needles.add("discover it")
        for hay in haystacks:
            for needle in needles:
                if len(needle) < 3:
                    continue
                if _contains_as_words(hay, needle):
                    # Family stem matches score lower than specific product names
                    score_len = len(needle)
                    if needle == "discover it":
                        score_len = 3
                    hits.append((score_len, needle, card))

    if not hits:
        # Soft prefix: account text is a stem of longer product names (e.g. "Venture")
        soft: list[tuple[int, str, dict]] = []
        for card in catalog:
            if not _same_issuer(institution_name, card["provider"]):
                continue
            short = _short_name(card)
            for hay in haystacks:
                if len(hay) >= 4 and (short == hay or short.startswith(hay + " ")):
                    soft.append((len(hay), hay, card))
        if soft:
            seen = set()
            candidates = []
            for _, _, card in sorted(soft, key=lambda x: -x[0]):
                if card["id"] in seen:
                    continue
                seen.add(card["id"])
                candidates.append(
                    {
                        "id": card["id"],
                        "name": card["name"],
                        "provider": card["provider"],
                        "score": 1,
                    }
                )
            return {
                "matched_card_id": None,
                "confidence": "ambiguous" if len(candidates) > 1 else "low",
                "candidates": candidates[:5],
            }
        return {"matched_card_id": None, "confidence": "none", "candidates": []}

    # Longest needle length among hits
    max_len = max(h[0] for h in hits)
    longest = [h for h in hits if h[0] == max_len]
    # Unique card among longest hits?
    card_ids = {h[2]["id"] for h in longest}

    # Build candidate list (unique cards, longest first)
    seen = set()
    candidates = []
    for length, needle, card in sorted(hits, key=lambda x: -x[0]):
        if card["id"] in seen:
            continue
        seen.add(card["id"])
        candidates.append(
            {
                "id": card["id"],
                "name": card["name"],
                "provider": card["provider"],
                "score": length,
            }
        )
        if len(candidates) >= 5:
            break

    if len(card_ids) != 1:
        return {
            "matched_card_id": None,
            "confidence": "ambiguous",
            "candidates": candidates,
        }

    card = longest[0][2]
    short = _short_name(card)

    # Prefix ambiguity: another same-issuer card has a longer short name that
    # starts with this short name, and no hay contains that longer name.
    for other in catalog:
        if other["id"] == card["id"]:
            continue
        if not _same_issuer(institution_name, other["provider"]):
            continue
        oshort = _short_name(other)
        if len(oshort) <= len(short):
            continue
        if oshort.startswith(short + " ") or oshort.startswith(short):
            # e.g. short "venture", oshort "venture x" / "ventureone"
            longer_seen = any(_contains_as_words(hay, oshort) for hay in haystacks)
            if not longer_seen and max_len <= len(short):
                return {
                    "matched_card_id": None,
                    "confidence": "ambiguous",
                    "candidates": candidates,
                }

    confidence = "high" if max_len >= 5 else "medium"
    return {
        "matched_card_id": card["id"],
        "matched_card_name": card["name"],
        "confidence": confidence,
        "candidates": candidates,
    }


def build_wallet_suggestions(user_id: int) -> dict:
    catalog = load_card_catalog()
    items = {i.id: i for i in PlaidItem.query.filter_by(user_id=user_id).all()}
    accounts = (
        Account.query.filter_by(user_id=user_id, is_active=True, type="credit")
        .order_by(Account.id)
        .all()
    )

    suggestions = []
    for acct in accounts:
        if not is_counted(acct):
            continue
        item = items.get(acct.item_id)
        institution = item.institution_name if item else None
        match = match_account_to_catalog(
            acct.name, acct.official_name, institution, catalog
        )
        suggestions.append(
            {
                "account_id": acct.id,
                "name": acct.name,
                "official_name": acct.official_name,
                "mask": acct.mask,
                "institution_name": institution,
                "matched_card_id": match.get("matched_card_id"),
                "matched_card_name": match.get("matched_card_name"),
                "confidence": match.get("confidence"),
                "candidates": match.get("candidates") or [],
            }
        )

    return {"suggestions": suggestions}
