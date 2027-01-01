"""Live Home overview: section totals, bar slices, duplicate flags."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from app.models import Account, InvestmentHolding, PlaidItem, Security
from app.services.account_buckets import home_section, is_counted, is_suspected_duplicate
from app.services.duplicates import duplicate_payload
from app.services.illiquid import load_assets, portfolio_value

def _dec(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def build_pie(entries: list[dict]) -> dict:
    """Build pie slices. Zeros omitted. Mixed signs: pie of positives, list negatives."""
    rows: list[dict] = []
    for entry in entries:
        amount = _dec(entry.get("amount"))
        if amount == 0:
            continue
        rows.append({**entry, "amount": amount})

    total = sum((row["amount"] for row in rows), Decimal("0"))
    positives = [row for row in rows if row["amount"] > 0]
    negatives = [row for row in rows if row["amount"] < 0]

    if positives:
        pie_rows = positives
    elif negatives:
        pie_rows = [{**row, "amount": abs(row["amount"])} for row in negatives]
    else:
        pie_rows = []

    pie_total = sum((row["amount"] for row in pie_rows), Decimal("0"))
    slices = []
    for row in pie_rows:
        percent = (row["amount"] / pie_total * 100) if pie_total else Decimal("0")
        slices.append(
            {
                "id": row.get("id"),
                "label": row.get("label"),
                "sublabel": row.get("sublabel"),
                "amount": float(row["amount"]),
                "percent": round(float(percent), 2),
            }
        )
    slices.sort(key=lambda s: s["amount"], reverse=True)
    return {
        "total": float(total),
        "empty": not rows,
        "has_negatives": bool(positives and negatives),
        "negatives": [
            {
                "id": row.get("id"),
                "label": row.get("label"),
                "sublabel": row.get("sublabel"),
                "amount": float(row["amount"]),
            }
            for row in negatives
        ]
        if positives
        else [],
        "slices": slices,
    }


def build_overview(user_id: int) -> dict:
    items = {item.id: item for item in PlaidItem.query.filter_by(user_id=user_id).all()}
    accounts = (
        Account.query.filter_by(user_id=user_id, is_active=True).order_by(Account.id).all()
    )
    by_id = {acct.id: acct for acct in accounts}

    grouped: dict[str, list[dict]] = defaultdict(list)
    cash = investments = retirement = liabilities = Decimal("0")
    for acct in accounts:
        if not is_counted(acct):
            continue
        section = home_section(acct)
        item = items.get(acct.item_id)
        balance = _dec(acct.current_balance)
        amount = abs(balance) if section == "liabilities" else balance
        if section == "cash":
            cash += amount
        elif section == "investments":
            investments += amount
        elif section == "retirement":
            retirement += amount
        elif section == "liabilities":
            liabilities += amount
        grouped[section].append(
            {
                "id": acct.id,
                "label": acct.name or f"Account {acct.id}",
                "sublabel": item.institution_name if item else None,
                "amount": amount,
            }
        )

    illiquid = portfolio_value(load_assets(user_id))
    illiquid_total = _dec(illiquid["total"])
    illiquid_entries = [
        {
            "id": f"illiquid-{asset['id']}",
            "label": asset["name"],
            "sublabel": asset.get("kind_label"),
            "amount": asset["counted_value"],
        }
        for asset in illiquid["assets"]
    ]

    liquid = cash + investments
    assets = liquid + retirement + illiquid_total
    net_worth = assets - liabilities

    holdings_by_account = _holdings_by_account(user_id)

    sections = {
        "cash": {"label": "Cash", **build_pie(grouped["cash"])},
        "investments": {"label": "Investments", **build_pie(grouped["investments"])},
        "retirement": {"label": "Retirement", **build_pie(grouped["retirement"])},
        "illiquid": {"label": "Illiquid", **build_pie(illiquid_entries)},
        "liabilities": {"label": "Liabilities", **build_pie(grouped["liabilities"])},
    }
    _attach_holdings(sections["investments"], holdings_by_account)
    _attach_holdings(sections["retirement"], holdings_by_account)
    # Keep section totals aligned with bucket sums even if a section is empty.
    sections["cash"]["total"] = float(cash)
    sections["investments"]["total"] = float(investments)
    sections["retirement"]["total"] = float(retirement)
    sections["illiquid"]["total"] = float(illiquid_total)
    sections["liabilities"]["total"] = float(liabilities)

    duplicates = []
    for acct in accounts:
        if not is_suspected_duplicate(acct) or acct.is_hidden:
            continue
        orig = duplicate_payload(acct, by_id, items)
        item = items.get(acct.item_id)
        duplicates.append(
            {
                "account_id": acct.id,
                "name": acct.name,
                "mask": acct.mask,
                "type": acct.type,
                "subtype": acct.subtype,
                "institution_name": item.institution_name if item else None,
                "current_balance": float(acct.current_balance)
                if acct.current_balance is not None
                else None,
                "original": orig,
            }
        )

    return {
        "net_worth": {
            "assets": float(assets),
            "liquid_assets": float(liquid),
            "cash": float(cash),
            "investments": float(investments),
            "retirement_assets": float(retirement),
            "illiquid_assets": float(illiquid_total),
            "liabilities": float(liabilities),
            "net_worth": float(net_worth),
        },
        "sections": sections,
        "illiquid": illiquid,
        "duplicates": duplicates,
    }


def _holdings_by_account(user_id: int) -> dict[int, list[dict]]:
    rows = InvestmentHolding.query.filter_by(user_id=user_id).all()
    sec_ids = {row.security_id for row in rows}
    securities = (
        {sec.id: sec for sec in Security.query.filter(Security.id.in_(sec_ids)).all()}
        if sec_ids
        else {}
    )
    grouped: dict[int, list[dict]] = defaultdict(list)
    for holding in rows:
        security = securities.get(holding.security_id)
        value = _dec(holding.institution_value)
        grouped[holding.account_id].append(
            {
                "id": holding.id,
                "ticker": security.ticker_symbol if security else None,
                "name": security.name if security else None,
                "quantity": float(holding.quantity) if holding.quantity is not None else None,
                "value": float(value),
            }
        )
    out: dict[int, list[dict]] = {}
    for account_id, items in grouped.items():
        items.sort(key=lambda row: row["value"], reverse=True)
        total = sum((_dec(row["value"]) for row in items), Decimal("0"))
        for row in items:
            percent = (_dec(row["value"]) / total * 100) if total else Decimal("0")
            row["percent"] = round(float(percent), 2)
        out[account_id] = items
    return out


def _attach_holdings(section: dict, holdings_by_account: dict[int, list[dict]]) -> None:
    for slice_row in section.get("slices") or []:
        account_id = slice_row.get("id")
        if not isinstance(account_id, int):
            continue
        slice_row["holdings"] = list(holdings_by_account.get(account_id) or [])
