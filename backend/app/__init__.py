from flask import Flask
from flask_cors import CORS

from app.config import Config
from app.extensions import db


def create_app(config_object: type = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["FRONTEND_ORIGIN"]}},
        supports_credentials=True,
    )

    db.init_app(app)

    from app.blueprints.health import bp as health_bp
    from app.blueprints.plaid_routes import bp as plaid_bp
    from app.blueprints.sync_routes import bp as sync_bp
    from app.blueprints.accounts import bp as accounts_bp
    from app.blueprints.mart import bp as mart_bp
    from app.blueprints.forecast import bp as forecast_bp
    from app.blueprints.cards import bp as cards_bp
    from app.blueprints.recurring import bp as recurring_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(plaid_bp, url_prefix="/api/plaid")
    app.register_blueprint(sync_bp, url_prefix="/api/sync")
    app.register_blueprint(accounts_bp, url_prefix="/api")
    app.register_blueprint(mart_bp, url_prefix="/api/mart")
    app.register_blueprint(forecast_bp, url_prefix="/api/forecast")
    app.register_blueprint(cards_bp, url_prefix="/api/cards")
    app.register_blueprint(recurring_bp, url_prefix="/api/recurring")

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
