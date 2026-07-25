from app.extensions import db
from app.models import User
from flask import current_app


def ensure_default_user() -> User:
    """Ensure the single personal user row exists (id from config when possible)."""
    user_id = current_app.config["DEFAULT_USER_ID"]
    email = current_app.config["DEFAULT_USER_EMAIL"]

    user = db.session.get(User, user_id)
    if user:
        return user

    by_email = User.query.filter_by(email=email).first()
    if by_email:
        return by_email

    # Create with explicit id for deterministic single-user mode
    user = User(id=user_id, email=email, display_name="Personal")
    db.session.add(user)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        user = User.query.filter_by(email=email).first() or db.session.get(User, user_id)
        if not user:
            raise
    return user


def current_user_id() -> int:
    return current_app.config["DEFAULT_USER_ID"]
