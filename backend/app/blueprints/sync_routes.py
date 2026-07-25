from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models import PlaidItem, RawPayload
from app.services.bootstrap import current_user_id
from app.services.ingest import sync_item
from app.services.mart_refresh import refresh_marts_for_user

bp = Blueprint("sync", __name__)


@bp.post("/<int:item_id>")
def sync_one(item_id: int):
    item = db.session.get(PlaidItem, item_id)
    if not item or item.user_id != current_user_id():
        return jsonify({"error": "Item not found"}), 404
    try:
        result = sync_item(item_id)
    except Exception as exc:
        item.error = str(exc)
        item.status = "sync_error"
        db.session.commit()
        return jsonify({"error": "Sync failed", "detail": str(exc)}), 502
    return jsonify(result)


@bp.post("/all")
def sync_all():
    user_id = current_user_id()
    items = PlaidItem.query.filter_by(user_id=user_id, status="active").all()
    results = []
    errors = []
    for item in items:
        try:
            results.append(sync_item(item.id))
        except Exception as exc:
            item.error = str(exc)
            item.status = "sync_error"
            db.session.commit()
            errors.append({"item_id": item.id, "error": str(exc)})
    return jsonify({"synced": results, "errors": errors})


@bp.post("/marts")
def refresh_marts():
    stats = refresh_marts_for_user(current_user_id())
    return jsonify(stats)


@bp.post("/webhook")
def webhook():
    """Stub for Plaid webhooks — logs payload to raw and returns 200."""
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

    # Optionally trigger sync when TRANSACTIONS webhook arrives
    webhook_type = body.get("webhook_type")
    webhook_code = body.get("webhook_code")
    item_id = body.get("item_id")
    triggered = None
    if webhook_type == "TRANSACTIONS" and item_id:
        item = PlaidItem.query.filter_by(plaid_item_id=item_id).first()
        if item:
            try:
                triggered = sync_item(item.id)
            except Exception as exc:
                return jsonify({"received": True, "sync_error": str(exc)}), 200

    return jsonify(
        {
            "received": True,
            "webhook_type": webhook_type,
            "webhook_code": webhook_code,
            "sync": triggered,
        }
    )
