from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.services.bootstrap import current_user_id
from app.services.spend_profile import build_spend_profile
from app.services.wallet_match import build_wallet_suggestions

bp = Blueprint("cards", __name__)


@bp.get("/spend-profile")
def spend_profile():
    user_id = current_user_id()
    months = request.args.get("months", default=3, type=int) or 3
    return jsonify(build_spend_profile(user_id, months=months))


@bp.get("/wallet-suggestions")
def wallet_suggestions():
    user_id = current_user_id()
    return jsonify(build_wallet_suggestions(user_id))
