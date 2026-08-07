from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.services.bootstrap import current_user_id
from app.services.budget import build_monthly_budget, upsert_budget_goal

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
