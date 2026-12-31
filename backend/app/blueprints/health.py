from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from app.extensions import db

bp = Blueprint("health", __name__)


def _db_status() -> tuple[str, bool]:
    try:
        db.session.execute(text("SELECT 1"))
        return "ok", True
    except Exception as exc:  # noqa: BLE001 — surface connectivity only
        current_app.logger.warning("Health DB check failed: %s", exc)
        return "error", False


@bp.get("/health")
def health_root():
    """Unauthenticated liveness for Coolify / load balancers (always HTTP 200)."""
    db_state, ok = _db_status()
    return jsonify({"status": "ok" if ok else "degraded", "database": db_state}), 200


@bp.get("/api/health")
def health():
    """Back-compat health used by local docker-compose docs and the SPA."""
    db_state, ok = _db_status()
    return jsonify({"status": "ok" if ok else "degraded", "database": db_state}), 200
