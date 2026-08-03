from __future__ import annotations

from flask import Blueprint, jsonify

from app.services.bootstrap import current_user_id
from app.services.recurring import detect_recurring

bp = Blueprint("recurring", __name__)


@bp.get("")
@bp.get("/")
def list_recurring():
    """Detect recurring payments / subscriptions from synced transactions."""
    user_id = current_user_id()
    return jsonify(detect_recurring(user_id))
