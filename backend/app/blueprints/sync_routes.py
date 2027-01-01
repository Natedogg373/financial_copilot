from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models import PlaidItem, RawPayload
from app.services.bootstrap import current_user_id
from app.services.ingest import persist_item_error, sync_item
from app.services.mart_refresh import refresh_marts_for_user
from app.services.plaid_errors import parse_plaid_error

bp = Blueprint("sync", __name__)

@bp.post("/<int:item_id>")
def sync_one(item_id: int):
    item = db.session.get(PlaidItem, item_id)
    if not item or item.user_id != current_user_id():
        return jsonify({"error": "Item not found"}), 404
    if item.status == "disconnected":
        return jsonify(
            {
                "error": "Item is disconnected. History was kept. Use Connect institution to link it again."
            }
        ), 409
    try:
        result = sync_item(item_id)
    except Exception as exc:
        parsed = parse_plaid_error(exc)
        item = db.session.get(PlaidItem, item_id)
        return jsonify(
            {
                "error": parsed["user_message"],
                "detail": parsed["user_message"],
                "error_code": parsed["error_code"],
                "item": {
                    "id": item.id,
                    "status": item.status,
                    "error": item.error,
                    "error_code": item.error_code,
                }
                if item
                else None,
            }
        ), 502
    return jsonify(result)


@bp.post("/all")
def sync_all():
    user_id = current_user_id()
    items = (
        PlaidItem.query.filter_by(user_id=user_id)
        .filter(PlaidItem.status != "disconnected")
        .all()
    )
    results = []
    errors = []
    for item in items:
        try:
            results.append(sync_item(item.id))
        except Exception as exc:
            parsed = parse_plaid_error(exc)
            errors.append(
                {
                    "item_id": item.id,
                    "error": parsed["user_message"],
                    "error_code": parsed["error_code"],
                }
            )
    return jsonify({"synced": results, "errors": errors})


@bp.post("/marts")
def refresh_marts():
    stats = refresh_marts_for_user(current_user_id())
    return jsonify(stats)


@bp.post("/webhook")
def webhook():
    """Plaid webhooks — store payload; apply ITEM repair codes; sync TRANSACTIONS."""
    body = request.get_json(silent=True) or {}
    db.session.add(
        RawPayload(
            user_id=current_user_id(),
            plaid_item_id=body.get("item_id"),
            source="webhook",
            payload=body,
        )
    )
    db.session.commit()

    webhook_type = body.get("webhook_type")
    webhook_code = body.get("webhook_code")
    item_id = body.get("item_id")
    triggered = None
    item_update = None

    if item_id:
        item = PlaidItem.query.filter_by(plaid_item_id=item_id).first()
    else:
        item = None

    if item and webhook_type == "ITEM":
        item_update = _apply_item_webhook(item, webhook_code, body)
        if (webhook_code or "").upper() == "LOGIN_REPAIRED":
            try:
                triggered = sync_item(item.id)
            except Exception as exc:
                parsed = parse_plaid_error(exc)
                return jsonify(
                    {
                        "received": True,
                        "webhook_type": webhook_type,
                        "webhook_code": webhook_code,
                        "item_update": item_update,
                        "sync_error": parsed["user_message"],
                    }
                ), 200

    if webhook_type == "TRANSACTIONS" and item:
        try:
            triggered = sync_item(item.id)
        except Exception as exc:
            parsed = parse_plaid_error(exc)
            return jsonify({"received": True, "sync_error": parsed["user_message"]}), 200

    return jsonify(
        {
            "received": True,
            "webhook_type": webhook_type,
            "webhook_code": webhook_code,
            "sync": triggered,
            "item_update": item_update,
        }
    )


def _apply_item_webhook(item: PlaidItem, webhook_code: str | None, body: dict) -> dict:
    code = (webhook_code or "").upper()
    if code == "ERROR":
        persist_item_error(item, body.get("error") or body)
        db.session.commit()
        return {"status": item.status, "error_code": item.error_code}
    if code in {"PENDING_EXPIRATION", "PENDING_DISCONNECT", "NEW_ACCOUNTS_AVAILABLE"}:
        persist_item_error(item, {"error_code": code})
        if code == "NEW_ACCOUNTS_AVAILABLE":
            item.status = "needs_attention"
        db.session.commit()
        return {"status": item.status, "error_code": item.error_code}
    if code == "LOGIN_REPAIRED":
        item.error = None
        item.error_code = None
        item.status = "active"
        db.session.commit()
        return {"status": item.status, "error_code": None}
    return {"status": item.status, "error_code": item.error_code}
