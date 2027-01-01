from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models import EquityGrant, IlliquidAsset, IlliquidLot, IlliquidValuation
from app.models.illiquid import ILLIQUID_KINDS
from app.services.bootstrap import current_user_id
from app.services.illiquid import load_assets, portfolio_value
from app.services.mart_refresh import refresh_marts_for_user

bp = Blueprint("illiquid", __name__)

GRANT_TYPES = {"ISO", "NSO", "RSU", "OTHER"}


def _parse_date(value, field: str) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid {field}") from exc


def _parse_decimal(value, field: str, *, required: bool = False) -> Decimal | None:
    if value in (None, ""):
        if required:
            raise ValueError(f"{field} is required")
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid {field}") from exc


def _refresh(user_id: int) -> None:
    try:
        refresh_marts_for_user(user_id)
    except Exception:
        db.session.rollback()


def _owned_asset(asset_id: int, user_id: int) -> IlliquidAsset | None:
    return IlliquidAsset.query.filter_by(id=asset_id, user_id=user_id).first()


def _payload():
    user_id = current_user_id()
    return portfolio_value(load_assets(user_id))


@bp.get("")
@bp.get("/")
def list_illiquid():
    return jsonify(_payload())


@bp.post("/assets")
def create_asset():
    user_id = current_user_id()
    body = request.get_json(silent=True) or {}
    kind = str(body.get("kind") or "private_equity").strip().lower()
    name = (body.get("name") or "").strip()
    if kind not in ILLIQUID_KINDS:
        return jsonify({"error": "kind must be private_equity, real_estate, or other"}), 400
    if not name:
        return jsonify({"error": "name is required"}), 400
    try:
        asset = IlliquidAsset(
            user_id=user_id,
            kind=kind,
            name=name,
            legal_name=(body.get("legal_name") or "").strip() or None,
            notes=(body.get("notes") or "").strip() or None,
        )
        db.session.add(asset)
        db.session.flush()
        _maybe_valuation(user_id, asset.id, body)
        if body.get("quantity") not in (None, ""):
            lot = IlliquidLot(
                user_id=user_id,
                asset_id=asset.id,
                quantity=_parse_decimal(body.get("quantity"), "quantity", required=True),
                cost_basis=_parse_decimal(body.get("cost_basis"), "cost_basis"),
                acquired_notes=(body.get("acquired_notes") or "").strip() or None,
            )
            db.session.add(lot)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    _refresh(user_id)
    return jsonify(_payload()), 201


@bp.patch("/assets/<int:asset_id>")
def update_asset(asset_id: int):
    user_id = current_user_id()
    asset = _owned_asset(asset_id, user_id)
    if not asset:
        return jsonify({"error": "Asset not found"}), 404
    body = request.get_json(silent=True) or {}
    try:
        if "kind" in body:
            kind = str(body.get("kind") or "").strip().lower()
            if kind not in ILLIQUID_KINDS:
                return jsonify({"error": "kind must be private_equity, real_estate, or other"}), 400
            asset.kind = kind
        if "name" in body:
            name = (body.get("name") or "").strip()
            if not name:
                return jsonify({"error": "name is required"}), 400
            asset.name = name
        if "legal_name" in body:
            asset.legal_name = (body.get("legal_name") or "").strip() or None
        if "notes" in body:
            asset.notes = (body.get("notes") or "").strip() or None
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    _refresh(user_id)
    return jsonify(_payload())


@bp.delete("/assets/<int:asset_id>")
def delete_asset(asset_id: int):
    user_id = current_user_id()
    asset = _owned_asset(asset_id, user_id)
    if not asset:
        return jsonify({"error": "Asset not found"}), 404
    db.session.delete(asset)
    db.session.commit()
    _refresh(user_id)
    return jsonify(_payload())


def _maybe_valuation(user_id: int, asset_id: int, body: dict) -> IlliquidValuation | None:
    if all(
        body.get(key) in (None, "")
        for key in ("as_of_date", "price_per_unit", "total_value", "valuation_notes")
    ):
        return None
    as_of = _parse_date(body.get("as_of_date") or date.today().isoformat(), "as_of_date")
    price = _parse_decimal(body.get("price_per_unit"), "price_per_unit")
    lump = _parse_decimal(body.get("total_value"), "total_value")
    if price is None and lump is None:
        raise ValueError("Set price_per_unit (FMV per share) or total_value")
    row = IlliquidValuation.query.filter_by(asset_id=asset_id, as_of_date=as_of).first()
    if not row:
        row = IlliquidValuation(user_id=user_id, asset_id=asset_id, as_of_date=as_of)
        db.session.add(row)
    if "price_per_unit" in body:
        row.price_per_unit = price
    if "total_value" in body:
        row.total_value = lump
    if "valuation_notes" in body or "notes" in body:
        row.notes = (body.get("valuation_notes") or body.get("notes") or "").strip() or None
    return row


@bp.post("/assets/<int:asset_id>/valuations")
def upsert_valuation(asset_id: int):
    user_id = current_user_id()
    asset = _owned_asset(asset_id, user_id)
    if not asset:
        return jsonify({"error": "Asset not found"}), 404
    body = request.get_json(silent=True) or {}
    try:
        if not _maybe_valuation(user_id, asset.id, {**body, "as_of_date": body.get("as_of_date") or date.today().isoformat()}):
            return jsonify({"error": "Set price_per_unit or total_value"}), 400
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    _refresh(user_id)
    return jsonify(_payload())


@bp.post("/assets/<int:asset_id>/lots")
def create_lot(asset_id: int):
    user_id = current_user_id()
    asset = _owned_asset(asset_id, user_id)
    if not asset:
        return jsonify({"error": "Asset not found"}), 404
    body = request.get_json(silent=True) or {}
    try:
        lot = IlliquidLot(
            user_id=user_id,
            asset_id=asset.id,
            quantity=_parse_decimal(body.get("quantity"), "quantity", required=True),
            cost_basis=_parse_decimal(body.get("cost_basis"), "cost_basis"),
            acquired_notes=(body.get("acquired_notes") or "").strip() or None,
        )
        db.session.add(lot)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    _refresh(user_id)
    return jsonify(_payload()), 201


@bp.patch("/lots/<int:lot_id>")
def update_lot(lot_id: int):
    user_id = current_user_id()
    lot = IlliquidLot.query.filter_by(id=lot_id, user_id=user_id).first()
    if not lot:
        return jsonify({"error": "Lot not found"}), 404
    body = request.get_json(silent=True) or {}
    try:
        if "quantity" in body:
            lot.quantity = _parse_decimal(body.get("quantity"), "quantity", required=True)
        if "cost_basis" in body:
            lot.cost_basis = _parse_decimal(body.get("cost_basis"), "cost_basis")
        if "acquired_notes" in body:
            lot.acquired_notes = (body.get("acquired_notes") or "").strip() or None
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    _refresh(user_id)
    return jsonify(_payload())


@bp.delete("/lots/<int:lot_id>")
def delete_lot(lot_id: int):
    user_id = current_user_id()
    lot = IlliquidLot.query.filter_by(id=lot_id, user_id=user_id).first()
    if not lot:
        return jsonify({"error": "Lot not found"}), 404
    db.session.delete(lot)
    db.session.commit()
    _refresh(user_id)
    return jsonify(_payload())


@bp.post("/assets/<int:asset_id>/grants")
def create_grant(asset_id: int):
    user_id = current_user_id()
    asset = _owned_asset(asset_id, user_id)
    if not asset:
        return jsonify({"error": "Asset not found"}), 404
    body = request.get_json(silent=True) or {}
    grant_type = str(body.get("grant_type") or "OTHER").strip().upper()
    if grant_type not in GRANT_TYPES:
        return jsonify({"error": "grant_type must be ISO, NSO, RSU, or OTHER"}), 400
    try:
        grant = EquityGrant(
            user_id=user_id,
            asset_id=asset.id,
            grant_code=(body.get("grant_code") or "").strip() or None,
            grant_type=grant_type,
            total_shares=_parse_decimal(body.get("total_shares"), "total_shares"),
            vested_shares=_parse_decimal(body.get("vested_shares"), "vested_shares"),
            vested_as_of=_parse_date(body.get("vested_as_of"), "vested_as_of"),
            exercised_shares=_parse_decimal(body.get("exercised_shares"), "exercised_shares"),
            strike_price=_parse_decimal(body.get("strike_price"), "strike_price"),
            expiration_date=_parse_date(body.get("expiration_date"), "expiration_date"),
            notes=(body.get("notes") or "").strip() or None,
        )
        db.session.add(grant)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    _refresh(user_id)
    return jsonify(_payload()), 201


@bp.patch("/grants/<int:grant_id>")
def update_grant(grant_id: int):
    user_id = current_user_id()
    grant = EquityGrant.query.filter_by(id=grant_id, user_id=user_id).first()
    if not grant:
        return jsonify({"error": "Grant not found"}), 404
    body = request.get_json(silent=True) or {}
    try:
        if "grant_type" in body:
            grant_type = str(body.get("grant_type") or "").strip().upper()
            if grant_type not in GRANT_TYPES:
                return jsonify({"error": "grant_type must be ISO, NSO, RSU, or OTHER"}), 400
            grant.grant_type = grant_type
        if "grant_code" in body:
            grant.grant_code = (body.get("grant_code") or "").strip() or None
        if "total_shares" in body:
            grant.total_shares = _parse_decimal(body.get("total_shares"), "total_shares")
        if "vested_shares" in body:
            grant.vested_shares = _parse_decimal(body.get("vested_shares"), "vested_shares")
        if "vested_as_of" in body:
            grant.vested_as_of = _parse_date(body.get("vested_as_of"), "vested_as_of")
        if "exercised_shares" in body:
            grant.exercised_shares = _parse_decimal(body.get("exercised_shares"), "exercised_shares")
        if "strike_price" in body:
            grant.strike_price = _parse_decimal(body.get("strike_price"), "strike_price")
        if "expiration_date" in body:
            grant.expiration_date = _parse_date(body.get("expiration_date"), "expiration_date")
        if "notes" in body:
            grant.notes = (body.get("notes") or "").strip() or None
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400
    _refresh(user_id)
    return jsonify(_payload())


@bp.delete("/grants/<int:grant_id>")
def delete_grant(grant_id: int):
    user_id = current_user_id()
    grant = EquityGrant.query.filter_by(id=grant_id, user_id=user_id).first()
    if not grant:
        return jsonify({"error": "Grant not found"}), 404
    db.session.delete(grant)
    db.session.commit()
    _refresh(user_id)
    return jsonify(_payload())
