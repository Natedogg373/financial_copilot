from pathlib import Path

from flask import Flask, send_from_directory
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

    app.register_blueprint(health_bp)
    app.register_blueprint(plaid_bp, url_prefix="/api/plaid")
    app.register_blueprint(sync_bp, url_prefix="/api/sync")
    app.register_blueprint(accounts_bp, url_prefix="/api")
    app.register_blueprint(mart_bp, url_prefix="/api/mart")

    docs_candidates = [
        Path(__file__).resolve().parents[2] / "docs",  # repo root when running from monorepo
        Path("/docs"),  # docker volume mount
        Path(__file__).resolve().parents[1] / "docs",
    ]
    docs_dir = next((p for p in docs_candidates if p.is_dir()), docs_candidates[0])

    @app.get("/docs/")
    @app.get("/docs/<path:filename>")
    def serve_docs(filename: str = "index.html"):
        return send_from_directory(docs_dir, filename)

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
