from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.crypto import encrypt_token
from app.extensions import db
from app.models import PlaidItem
from app.services.bootstrap import current_user_id
from app.services import plaid_client
from app.services.disconnect import disconnect_item
from app.services.ingest import sync_item

bp = Blueprint("plaid", __name__)


def _require_plaid_keys():
    if not current_app.config.get("PLAID_CLIENT_ID") or not current_app.config.get("PLAID_SECRET"):
        return jsonify(
            {
                "error": "Plaid credentials missing",
                "hint": "Set PLAID_CLIENT_ID and PLAID_SECRET in .env (sandbox keys are fine to start)",
            }
        ), 503
    return None


@bp.post("/link-token")
def create_link_token():
    err = _require_plaid_keys()
    if err:
        return err
    user_id = current_user_id()
    try:
        token = plaid_client.create_link_token(str(user_id))
    except Exception as exc:
        return jsonify({"error": "Failed to create link token", "detail": str(exc)}), 502
    return jsonify({"link_token": token, "plaid_env": current_app.config["PLAID_ENV"]})


@bp.post("/exchange")
def exchange_public_token():
    err = _require_plaid_keys()
    if err:
        return err

    body = request.get_json(silent=True) or {}
    public_token = body.get("public_token")
    metadata = body.get("metadata") or {}
    if not public_token:
        return jsonify({"error": "public_token is required"}), 400

    try:
        exchanged = plaid_client.exchange_public_token(public_token)
    except Exception as exc:
        return jsonify({"error": "Token exchange failed", "detail": str(exc)}), 502

    institution = metadata.get("institution") or {}
    user_id = current_user_id()

    existing = PlaidItem.query.filter_by(plaid_item_id=exchanged["item_id"]).first()
    if existing:
        existing.access_token_encrypted = encrypt_token(exchanged["access_token"])
        existing.institution_id = institution.get("institution_id") or existing.institution_id
        existing.institution_name = institution.get("name") or existing.institution_name
        existing.status = "active"
        existing.error = None
        item = existing
    else:
        item = PlaidItem(
            user_id=user_id,
            plaid_item_id=exchanged["item_id"],
            access_token_encrypted=encrypt_token(exchanged["access_token"]),
            institution_id=institution.get("institution_id"),
            institution_name=institution.get("name"),
            products=current_app.config["PLAID_PRODUCTS"],
            status="active",
        )
        db.session.add(item)

    db.session.commit()

    sync_result = None
    try:
        sync_result = sync_item(item.id)
    except Exception as exc:
        db.session.rollback()
        item = db.session.get(PlaidItem, item.id)
        if item:
            item.error = str(exc)
            item.status = "sync_error"
            db.session.commit()
        return jsonify(
            {
                "item": _item_dict(item) if item else None,
                "warning": "Item linked but initial sync failed",
                "detail": str(exc),
            }
        ), 202

    return jsonify({"item": _item_dict(item), "sync": sync_result})


@bp.get("/items")
def list_items():
    user_id = current_user_id()
    items = PlaidItem.query.filter_by(user_id=user_id).order_by(PlaidItem.id.desc()).all()
    return jsonify({"items": [_item_dict(i) for i in items]})


@bp.delete("/items/<int:item_id>")
def disconnect(item_id: int):
    """Remove Item at Plaid (frees a connection) and delete local data for it."""
    err = _require_plaid_keys()
    if err:
        return err
    try:
        result = disconnect_item(item_id, current_user_id())
    except LookupError:
        return jsonify({"error": "Item not found"}), 404
    except Exception as exc:
        db.session.rollback()
        return jsonify({"error": "Disconnect failed", "detail": str(exc)}), 502

    status = 200 if result.get("plaid_removed") else 207
    return jsonify(result), status


def _item_dict(item: PlaidItem) -> dict:
    return {
        "id": item.id,
        "plaid_item_id": item.plaid_item_id,
        "institution_id": item.institution_id,
        "institution_name": item.institution_name,
        "status": item.status,
        "last_synced_at": item.last_synced_at.isoformat() if item.last_synced_at else None,
        "error": item.error,
        "products": item.products,
    }
