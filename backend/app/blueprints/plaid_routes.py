from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify, request

from app.crypto import decrypt_token, encrypt_token
from app.extensions import db
from app.models import PlaidItem
from app.services.bootstrap import current_user_id
from app.services import plaid_client
from app.services.disconnect import disconnect_item
from app.services.ingest import sync_item
from app.services.item_match import match_link_metadata
from app.services.plaid_errors import (
    friendly_error_for_item,
    item_needs_account_selection,
    item_needs_reconnect,
    parse_plaid_error,
)

bp = Blueprint("plaid", __name__)
logger = logging.getLogger(__name__)


def _require_plaid_keys():
    if not current_app.config.get("PLAID_CLIENT_ID") or not current_app.config.get("PLAID_SECRET"):
        return jsonify(
            {
                "error": "Plaid credentials missing",
                "hint": "Set PLAID_CLIENT_ID and PLAID_SECRET in .env (sandbox keys are fine to start)",
            }
        ), 503
    return None


def _get_owned_item(item_id: int) -> PlaidItem | None:
    item = db.session.get(PlaidItem, item_id)
    if not item or item.user_id != current_user_id():
        return None
    return item


@bp.post("/link-token")
def create_link_token():
    err = _require_plaid_keys()
    if err:
        return err
    user_id = current_user_id()
    body = request.get_json(silent=True) or {}
    item_id = body.get("item_id")
    account_selection = bool(body.get("account_selection"))
    try:
        if item_id is not None:
            item = _get_owned_item(int(item_id))
            if not item:
                return jsonify({"error": "Item not found"}), 404
            if item.status == "disconnected":
                return jsonify(
                    {
                        "error": (
                            "This institution was disconnected at Plaid. "
                            "Use Connect institution to link it again; history was kept."
                        )
                    }
                ), 409
            access_token = decrypt_token(item.access_token_encrypted)
            if item_needs_account_selection(item):
                account_selection = True
            token = plaid_client.create_link_token(
                str(user_id),
                access_token=access_token,
                account_selection=account_selection,
            )
            return jsonify(
                {
                    "link_token": token,
                    "plaid_env": current_app.config["PLAID_ENV"],
                    "update_mode": True,
                    "item_id": item.id,
                    "account_selection": account_selection,
                }
            )
        token = plaid_client.create_link_token(str(user_id))
    except Exception as exc:
        logger.exception("Failed to create Plaid link token")
        parsed = parse_plaid_error(exc)
        return jsonify({"error": "Failed to create link token", "detail": parsed["user_message"]}), 502
    return jsonify({"link_token": token, "plaid_env": current_app.config["PLAID_ENV"], "update_mode": False})


@bp.post("/items/<int:item_id>/reconnect")
def complete_reconnect(item_id: int):
    """Finish Link update mode: keep the same Item/token and resync. Do not exchange."""
    err = _require_plaid_keys()
    if err:
        return err
    item = _get_owned_item(item_id)
    if not item:
        return jsonify({"error": "Item not found"}), 404
    if item.status == "disconnected":
        return jsonify(
            {
                "error": (
                    "This institution was disconnected at Plaid, so update mode cannot "
                    "repair it. History is still stored. Use Connect institution to link it again."
                )
            }
        ), 409

    # Mark repaired before sync so a killed worker / follow-up exception cannot
    # roll back the Link success. Sync failures are stored as a friendly error.
    item.error = None
    item.error_code = None
    item.status = "active"
    db.session.commit()

    try:
        sync_result = sync_item(item.id)
    except Exception as exc:
        logger.exception(
            "Plaid reconnect sync failed for item_id=%s plaid_item_id=%s",
            item.id,
            item.plaid_item_id,
        )
        item = db.session.get(PlaidItem, item.id)
        parsed = parse_plaid_error(exc)
        return jsonify(
            {
                "item": _item_dict(item) if item else None,
                "reconnected": True,
                "warning": "Reconnected at Plaid but sync failed",
                "error": parsed["user_message"],
                "detail": parsed["user_message"],
                "error_code": parsed["error_code"],
            }
        ), 202

    item = db.session.get(PlaidItem, item.id)
    return jsonify({"item": _item_dict(item), "sync": sync_result, "reconnected": True})


@bp.post("/exchange")
def exchange_public_token():
    err = _require_plaid_keys()
    if err:
        return err

    body = request.get_json(silent=True) or {}
    public_token = body.get("public_token")
    metadata = body.get("metadata") or {}
    confirm_new_item = bool(body.get("confirm_new_item"))
    if not public_token:
        return jsonify({"error": "public_token is required"}), 400

    user_id = current_user_id()
    if not confirm_new_item:
        conflict = match_link_metadata(user_id, metadata)
        if conflict:
            return jsonify(
                {
                    "error": conflict["message"],
                    "action": conflict["action"],
                    "existing_item": _item_dict(conflict["item"]),
                    "matched_accounts": conflict["matched_accounts"],
                }
            ), 409

    try:
        exchanged = plaid_client.exchange_public_token(public_token)
    except Exception as exc:
        logger.exception("Plaid public-token exchange failed")
        parsed = parse_plaid_error(exc)
        return jsonify({"error": "Token exchange failed", "detail": parsed["user_message"]}), 502

    institution = metadata.get("institution") or {}

    existing = PlaidItem.query.filter_by(plaid_item_id=exchanged["item_id"]).first()
    if existing:
        if existing.user_id != user_id:
            return jsonify({"error": "Item not found"}), 404
        existing.access_token_encrypted = encrypt_token(exchanged["access_token"])
        existing.institution_id = institution.get("institution_id") or existing.institution_id
        existing.institution_name = institution.get("name") or existing.institution_name
        existing.status = "active"
        existing.error = None
        existing.error_code = None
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
        logger.exception("Plaid initial sync failed for item_id=%s", item.id)
        item = db.session.get(PlaidItem, item.id)
        parsed = parse_plaid_error(exc)
        return jsonify(
            {
                "item": _item_dict(item) if item else None,
                "warning": "Item linked but initial sync failed",
                "error": parsed["user_message"],
                "detail": parsed["user_message"],
            }
        ), 202

    return jsonify({"item": _item_dict(item), "sync": sync_result})


@bp.get("/items")
def list_items():
    user_id = current_user_id()
    items = PlaidItem.query.filter_by(user_id=user_id).order_by(PlaidItem.id.desc()).all()

    def _sort_key(item: PlaidItem):
        if item_needs_reconnect(item):
            return (0, -item.id)
        if item.status == "sync_error":
            return (1, -item.id)
        if item.status == "disconnected":
            return (3, -item.id)
        return (2, -item.id)

    items = sorted(items, key=_sort_key)
    return jsonify({"items": [_item_dict(i) for i in items]})


@bp.delete("/items/<int:item_id>")
def disconnect(item_id: int):
    """Soft-disconnect by default (keep history). Pass ?purge=true to delete local rows."""
    err = _require_plaid_keys()
    if err:
        return err
    purge = str(request.args.get("purge") or "").lower() in {"1", "true", "yes"}
    try:
        result = disconnect_item(item_id, current_user_id(), purge=purge)
    except LookupError:
        return jsonify({"error": "Item not found"}), 404
    except Exception as exc:
        logger.exception("Plaid disconnect failed for item_id=%s", item_id)
        db.session.rollback()
        parsed = parse_plaid_error(exc)
        return jsonify({"error": "Disconnect failed", "detail": parsed["user_message"]}), 502

    if result.get("error"):
        return jsonify(result), 409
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
        "error": friendly_error_for_item(item),
        "error_code": item.error_code or None,
        "products": item.products,
        "needs_reconnect": item_needs_reconnect(item),
        "needs_account_selection": item_needs_account_selection(item),
        "history_kept": item.status == "disconnected",
    }
