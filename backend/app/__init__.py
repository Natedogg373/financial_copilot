import logging

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from app.base_path import normalize_base_path
from app.config import Config
from app.extensions import db

logger = logging.getLogger(__name__)

_WEAK_SECRET_KEYS = frozenset(
    {
        "",
        "dev-secret-change-me",
        "change-me-to-a-long-random-string",
    }
)


def _warn_if_insecure_config(app: Flask) -> None:
    """Log BYOK / localhost safety reminders; do not block local sandbox boot."""
    secret = (app.config.get("SECRET_KEY") or "").strip()
    if secret in _WEAK_SECRET_KEYS:
        logger.warning(
            "SECRET_KEY is still the example/default value. Set a long random "
            "SECRET_KEY in .env before linking real institutions."
        )
    if not (app.config.get("TOKEN_ENCRYPTION_KEY") or "").strip():
        logger.warning(
            "TOKEN_ENCRYPTION_KEY is empty; Plaid tokens will derive from SECRET_KEY. "
            "Generate a Fernet key for anything beyond local sandbox."
        )
    if not (app.config.get("PLAID_CLIENT_ID") or "").strip() or not (
        app.config.get("PLAID_SECRET") or ""
    ).strip():
        logger.warning(
            "PLAID_CLIENT_ID / PLAID_SECRET are missing. Add sandbox keys to .env "
            "(see .env.example). Link-token requests will fail until they are set."
        )
    if (app.config.get("APP_PASSWORD") or "").strip() and secret in _WEAK_SECRET_KEYS:
        logger.warning(
            "APP_PASSWORD is set but SECRET_KEY is still weak. Session cookies "
            "are signed with SECRET_KEY — set a strong SECRET_KEY for self-hosting."
        )


def create_app(config_object: type = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    base = normalize_base_path(app.config.get("BASE_PATH"))
    app.config["BASE_PATH"] = base
    # Prefix is in PATH_INFO (proxy pass-through). Do not set APPLICATION_ROOT
    # to BASE_PATH — Flask would treat it as SCRIPT_NAME and url_for would
    # emit /login instead of /money/login (or double the prefix).
    app.config["APPLICATION_ROOT"] = "/"
    app.config["SESSION_COOKIE_NAME"] = "fc_session"
    app.config["SESSION_COOKIE_PATH"] = base or "/"

    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=app.config.get("PROXY_FIX_X_FOR", 1),
        x_proto=app.config.get("PROXY_FIX_X_PROTO", 1),
        x_host=app.config.get("PROXY_FIX_X_HOST", 1),
        x_port=app.config.get("PROXY_FIX_X_PORT", 1),
        # Default 0: prefix is already in PATH. Applying X-Forwarded-Prefix too
        # would make url_for emit /money/money/...
        x_prefix=app.config.get("PROXY_FIX_X_PREFIX", 0),
    )

    cors_paths = {r"/api/*": {"origins": app.config["FRONTEND_ORIGIN"]}}
    if base:
        cors_paths[rf"{base}/api/*"] = {"origins": app.config["FRONTEND_ORIGIN"]}
    CORS(app, resources=cors_paths, supports_credentials=True)

    db.init_app(app)
    _warn_if_insecure_config(app)

    from app.auth_gate import init_password_gate
    from app.blueprints.health import bp as health_bp
    from app.blueprints.plaid_routes import bp as plaid_bp
    from app.blueprints.sync_routes import bp as sync_bp
    from app.blueprints.accounts import bp as accounts_bp
    from app.blueprints.mart import bp as mart_bp
    from app.blueprints.forecast import bp as forecast_bp
    from app.blueprints.cards import bp as cards_bp
    from app.blueprints.recurring import bp as recurring_bp
    from app.blueprints.budget import bp as budget_bp
    from app.blueprints.home import bp as home_bp
    from app.blueprints.illiquid import bp as illiquid_bp
    from app.blueprints.tax import bp as tax_bp
    from app.spa import init_spa

    # Password gate before API blueprints so before_request hooks register early.
    init_password_gate(app)

    app.register_blueprint(health_bp, url_prefix=base or None)
    if base:
        from app.blueprints.health import health_root

        app.add_url_rule(
            "/health",
            endpoint="health_coolify",
            view_func=health_root,
            methods=["GET"],
        )
    app.register_blueprint(plaid_bp, url_prefix=f"{base}/api/plaid")
    app.register_blueprint(sync_bp, url_prefix=f"{base}/api/sync")
    app.register_blueprint(accounts_bp, url_prefix=f"{base}/api")
    app.register_blueprint(mart_bp, url_prefix=f"{base}/api/mart")
    app.register_blueprint(forecast_bp, url_prefix=f"{base}/api/forecast")
    app.register_blueprint(cards_bp, url_prefix=f"{base}/api/cards")
    app.register_blueprint(recurring_bp, url_prefix=f"{base}/api/recurring")
    app.register_blueprint(budget_bp, url_prefix=f"{base}/api/budget")
    app.register_blueprint(home_bp, url_prefix=f"{base}/api/home")
    app.register_blueprint(illiquid_bp, url_prefix=f"{base}/api/illiquid")
    app.register_blueprint(tax_bp, url_prefix=f"{base}/api/tax")

    # SPA catch-all last so /api/* and auth routes win.
    init_spa(app)

    def _json_unhandled_error(exc: BaseException):
        """Return JSON (not Werkzeug HTML) for unhandled errors; persist traceback."""
        if isinstance(exc, HTTPException) and exc.code is not None and exc.code < 500:
            return exc
        from app.services.error_log import persist_unhandled_exception
        from app.services.plaid_errors import parse_plaid_error

        persist_unhandled_exception(exc)
        parsed = parse_plaid_error(exc)
        message = parsed.get("user_message") or "Internal server error"
        return jsonify(
            {
                "error": message,
                "detail": message,
                "error_type": type(exc).__name__,
            }
        ), 500

    app.register_error_handler(Exception, _json_unhandled_error)
    app.register_error_handler(500, _json_unhandled_error)

    @app.before_request
    def _ensure_user_once():
        if app.config.get("_DEFAULT_USER_READY"):
            return
        try:
            from app.services.bootstrap import ensure_default_user

            ensure_default_user()
            app.config["_DEFAULT_USER_READY"] = True
        except Exception:
            # Tables may not exist yet during first boot / before migrations
            pass

    return app
