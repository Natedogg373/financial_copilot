from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.models import PlanInsertion
from app.services.bootstrap import current_user_id
from app.services.forecast.compose import (
    build_assumptions_view,
    compose_forecast,
    create_insertion,
    delete_insertion,
    get_retirement_plan,
    upsert_assumption,
    upsert_retirement_plan,
)

bp = Blueprint("forecast", __name__)


def _insertion_dict(row: PlanInsertion) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "category_key": row.category_key,
        "label": row.label,
        "flow_type": row.flow_type,
        "amount": float(row.amount),
        "amount_mode": row.amount_mode,
        "start_date": row.start_date.isoformat(),
        "end_date": row.end_date.isoformat() if row.end_date else None,
        "notes": row.notes,
    }


@bp.get("/chart")
def chart():
    mode = request.args.get("mode", "spend")
    if mode not in {"spend", "income", "liquid", "retirement", "net_worth"}:
        return jsonify({"error": "mode must be spend|income|liquid|retirement|net_worth"}), 400
    history_months = int(request.args.get("history_months", 24))
    horizon_years = int(request.args.get("horizon_years", 5))
    history_months = max(6, min(history_months, 36))
    horizon_years = max(1, min(horizon_years, 30))
    data = compose_forecast(
        current_user_id(),
        mode=mode,
        history_months=history_months,
        horizon_years=horizon_years,
    )
    return jsonify(data)


@bp.get("/assumptions")
def assumptions():
    return jsonify({"assumptions": build_assumptions_view(current_user_id())})


@bp.put("/assumptions")
def update_assumption():
    body = request.get_json(silent=True) or {}
    if not body.get("category_key"):
        return jsonify({"error": "category_key is required"}), 400
    row = upsert_assumption(current_user_id(), body)
    return jsonify(
        {
            "ok": True,
            "category_key": row.category_key,
            "trailing_avg_override": float(row.trailing_avg_override)
            if row.trailing_avg_override is not None
            else None,
            "trend_annual_override": float(row.trend_annual_override)
            if row.trend_annual_override is not None
            else None,
            "seasonality_override": row.seasonality_override,
        }
    )


@bp.get("/retirement")
def retirement_plan():
    return jsonify({"retirement": get_retirement_plan(current_user_id())})


@bp.put("/retirement")
def update_retirement_plan():
    body = request.get_json(silent=True) or {}
    upsert_retirement_plan(current_user_id(), body)
    return jsonify({"ok": True, "retirement": get_retirement_plan(current_user_id())})


@bp.get("/insertions")
def list_insertions():
    rows = (
        PlanInsertion.query.filter_by(user_id=current_user_id())
        .order_by(PlanInsertion.start_date.desc())
        .all()
    )
    return jsonify({"insertions": [_insertion_dict(r) for r in rows]})


@bp.post("/insertions")
def add_insertion():
    body = request.get_json(silent=True) or {}
    required = ["name", "amount", "start_date"]
    missing = [k for k in required if not body.get(k) and body.get(k) != 0]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400
    try:
        row = create_insertion(current_user_id(), body)
    except Exception as exc:
        return jsonify({"error": "Could not create insertion", "detail": str(exc)}), 400
    return jsonify({"insertion": _insertion_dict(row)}), 201


@bp.delete("/insertions/<int:insertion_id>")
def remove_insertion(insertion_id: int):
    ok = delete_insertion(current_user_id(), insertion_id)
    if not ok:
        return jsonify({"error": "Not found"}), 404
    return jsonify({"ok": True})
