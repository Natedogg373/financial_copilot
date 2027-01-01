from __future__ import annotations

from flask import Blueprint, jsonify

from app.services.bootstrap import current_user_id
from app.services.home import build_overview

bp = Blueprint("home", __name__)


@bp.get("/overview")
def overview():
    return jsonify(build_overview(current_user_id()))
