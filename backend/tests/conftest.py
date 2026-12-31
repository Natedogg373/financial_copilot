import os

import pytest

# Ensure create_app does not load a developer's real .env secrets into tests.
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://copilot:copilot@localhost:5432/financial_copilot",
)
os.environ["APP_PASSWORD"] = ""
os.environ["STATIC_FOLDER"] = ""


@pytest.fixture
def app_factory(tmp_path):
    """Build a Flask app with an isolated config object."""

    def _make(**overrides):
        from app import create_app
        from app.config import Config

        class TestConfig(Config):
            TESTING = True
            SECRET_KEY = "test-secret-key-not-for-production"
            APP_PASSWORD = ""
            STATIC_FOLDER = ""
            # Avoid real DB work in gate unit tests; health tests mock the session.
            SQLALCHEMY_DATABASE_URI = "sqlite+pysqlite:///:memory:"

        for key, value in overrides.items():
            setattr(TestConfig, key, value)

        application = create_app(TestConfig)
        application.config["_DEFAULT_USER_READY"] = True
        return application

    return _make


@pytest.fixture
def client(app_factory):
    application = app_factory()
    return application.test_client()
