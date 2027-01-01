"""Value manual illiquid assets. Only held lots / lump-sum marks count.

Unexercised option grants are tracked for expiration warnings and contribute $0.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.models import EquityGrant, IlliquidAsset, IlliquidLot, IlliquidValuation
from app.models.illiquid import ILLIQUID_KINDS

EXPIRING_SOON_DAYS = 30
KIND_LABELS = {
    "private_equity": "Private equity",
    "real_estate": "Real estate",
    "other": "Other",
}


def _dec(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _dec0(value: Any) -> Decimal:
    parsed = _dec(value)
    return parsed if parsed is not None else Decimal("0")


def latest_valuation(asset: IlliquidAsset) -> IlliquidValuation | None:
    vals = list(asset.valuations or [])
    if not vals:
        return None
    return max(vals, key=lambda v: (v.as_of_date, v.id or 0))


def grant_record(grant: EquityGrant, today: date | None = None) -> dict:
    """Reference-only. counted_value is always 0."""
    today = today or date.today()
    gtype = (grant.grant_type or "").upper()
    total = _dec0(grant.total_shares)
    vested = _dec0(grant.vested_shares)
    exercised = _dec0(grant.exercised_shares)
    expiration = grant.expiration_date
    days_to_expiration = (expiration - today).days if expiration else None
    return {
        "id": getattr(grant, "id", None),
        "asset_id": getattr(grant, "asset_id", None),
        "grant_code": grant.grant_code,
        "grant_type": gtype,
        "total_shares": float(total),
        "vested_shares": float(vested),
        "exercised_shares": float(exercised),
        "unvested_shares": float(max(total - vested, Decimal("0"))),
        "vested_unexercised": float(max(vested - exercised, Decimal("0"))),
        "strike_price": float(grant.strike_price) if grant.strike_price is not None else None,
        "vested_as_of": grant.vested_as_of.isoformat() if grant.vested_as_of else None,
        "expiration_date": expiration.isoformat() if expiration else None,
        "days_to_expiration": days_to_expiration,
        "expiring_soon": days_to_expiration is not None and days_to_expiration <= EXPIRING_SOON_DAYS,
        "expired": days_to_expiration is not None and days_to_expiration < 0,
        "notes": grant.notes,
        "counted_value": 0.0,
        "counted": False,
        "status": "reference_only",
    }


def lot_valuation(lot: IlliquidLot, price_per_unit: Decimal | None) -> dict:
    quantity = _dec0(lot.quantity)
    status = "included"
    counted = Decimal("0")
    if price_per_unit is None:
        status = "no_fmv"
    else:
        counted = quantity * price_per_unit
    return {
        "id": getattr(lot, "id", None),
        "asset_id": getattr(lot, "asset_id", None),
        "quantity": float(quantity),
        "cost_basis": float(lot.cost_basis) if lot.cost_basis is not None else None,
        "acquired_notes": lot.acquired_notes,
        "counted_value": float(counted),
        "counted": status == "included",
        "status": status,
    }


def asset_snapshot(asset: IlliquidAsset, today: date | None = None) -> dict:
    """Held quantity × unit FMV, or a lump-sum mark. Grants never add value."""
    today = today or date.today()
    valuation = latest_valuation(asset)
    price = _dec(valuation.price_per_unit) if valuation else None
    lump = _dec(valuation.total_value) if valuation else None
    lots = [lot_valuation(lot, price) for lot in (asset.lots or [])]
    grants = [grant_record(g, today) for g in (asset.grants or [])]

    if lots:
        counted = sum(
            (Decimal(str(row["counted_value"])) for row in lots if row["counted"]),
            Decimal("0"),
        )
        method = "lots_x_unit_price"
    elif lump is not None:
        counted = lump
        method = "lump_sum"
    else:
        counted = Decimal("0")
        method = "unvalued"

    return {
        "id": asset.id,
        "kind": asset.kind,
        "kind_label": KIND_LABELS.get(asset.kind, asset.kind),
        "name": asset.name,
        "legal_name": asset.legal_name,
        "notes": asset.notes,
        "price_per_unit": float(price) if price is not None else None,
        "total_value_mark": float(lump) if lump is not None else None,
        "as_of": valuation.as_of_date.isoformat() if valuation else None,
        "valuation_notes": valuation.notes if valuation else None,
        "valuation_method": method,
        "lots": lots,
        "grants": grants,
        "counted_value": float(counted),
        "expiring_soon": any(g["expiring_soon"] for g in grants),
    }


def portfolio_value(assets: list[IlliquidAsset], today: date | None = None) -> dict:
    today = today or date.today()
    snapshots = [asset_snapshot(a, today) for a in assets]
    total = sum((Decimal(str(s["counted_value"])) for s in snapshots), Decimal("0"))
    warnings = []
    for snap in snapshots:
        for grant in snap["grants"]:
            label = f"{snap['name']} {grant['grant_type']} {grant['grant_code'] or ''}".strip()
            if grant["expired"]:
                warnings.append(
                    {
                        "asset": snap["name"],
                        "grant_code": grant["grant_code"],
                        "message": f"{label} expired {grant['expiration_date']}.",
                        "expiration_date": grant["expiration_date"],
                    }
                )
            elif grant["expiring_soon"]:
                days = grant["days_to_expiration"]
                warnings.append(
                    {
                        "asset": snap["name"],
                        "grant_code": grant["grant_code"],
                        "message": (
                            f"{label} expires {grant['expiration_date']} "
                            f"({days} day{'' if days == 1 else 's'})."
                        ),
                        "expiration_date": grant["expiration_date"],
                    }
                )
    return {
        "as_of": today.isoformat(),
        "total": float(total),
        "assets": snapshots,
        "warnings": warnings,
        "horizon": (today + timedelta(days=EXPIRING_SOON_DAYS)).isoformat(),
        "kinds": [{"id": k, "label": KIND_LABELS[k]} for k in ILLIQUID_KINDS],
    }


def load_assets(user_id: int) -> list[IlliquidAsset]:
    from sqlalchemy.orm import selectinload

    return (
        IlliquidAsset.query.options(
            selectinload(IlliquidAsset.valuations),
            selectinload(IlliquidAsset.lots),
            selectinload(IlliquidAsset.grants),
        )
        .filter_by(user_id=user_id)
        .order_by(IlliquidAsset.id.asc())
        .all()
    )


def illiquid_total_for_user(user_id: int, today: date | None = None) -> Decimal:
    return Decimal(str(portfolio_value(load_assets(user_id), today)["total"]))
