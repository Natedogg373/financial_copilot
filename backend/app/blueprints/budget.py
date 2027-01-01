from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.models.categorize import MerchantCategoryRule
from app.services.bootstrap import current_user_id
from app.services.budget import build_monthly_budget, recategorize_transaction, upsert_budget_goal
from app.services.classify import SPEND_CATEGORIES, category_label

bp = Blueprint("budget", __name__)


@bp.get("/monthly")
def monthly():
    year_month = request.args.get("year_month") or None
    data = build_monthly_budget(current_user_id(), year_month=year_month)
    return jsonify(data)


@bp.put("/goals")
def update_goal():
    body = request.get_json(silent=True) or {}
    category_key = (body.get("category_key") or "").strip()
    if not category_key:
        return jsonify({"error": "category_key is required"}), 400

    if "amount" not in body:
        return jsonify({"error": "amount is required (number or null to reset)"}), 400

    raw = body.get("amount")
    if raw is None:
        amount = None
    else:
        try:
            amount = float(raw)
        except (TypeError, ValueError):
            return jsonify({"error": "amount must be a number or null"}), 400

    try:
        row = upsert_budget_goal(current_user_id(), category_key, amount)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "ok": True,
            "category_key": category_key,
            "amount": float(row.amount) if row is not None else None,
            "cleared": row is None,
        }
    )


@bp.post("/recategorize")
def recategorize():
    body = request.get_json(silent=True) or {}
    txn_id = body.get("transaction_id")
    category_key = (body.get("category_key") or "").strip()
    apply_to = (body.get("apply_to") or "transaction").strip().lower()
    try:
        txn_id = int(txn_id)
    except (TypeError, ValueError):
        return jsonify({"error": "transaction_id is required"}), 400
    if not category_key:
        return jsonify({"error": "category_key is required"}), 400
    try:
        result = recategorize_transaction(
            current_user_id(), txn_id, category_key, apply_to=apply_to
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(result)


@bp.get("/rules")
def list_rules():
    user_id = current_user_id()
    from app.services.classify import load_classify_context

    load_classify_context(user_id)
    rows = (
        MerchantCategoryRule.query.filter_by(user_id=user_id)
        .order_by(MerchantCategoryRule.priority.desc(), MerchantCategoryRule.id.asc())
        .all()
    )
    return jsonify(
        {
            "rules": [
                {
                    "id": row.id,
                    "pattern": row.pattern,
                    "match_type": row.match_type,
                    "category_key": row.category_key,
                    "label": category_label(row.category_key),
                    "priority": row.priority,
                    "enabled": row.enabled,
                    "is_default": row.is_default,
                }
                for row in rows
            ],
            "spend_categories": [
                {"key": key, "label": label} for key, label in SPEND_CATEGORIES.items()
            ],
        }
    )
