import os
from pathlib import Path

from dotenv import load_dotenv

# Load repo-root .env when running locally outside Compose
_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_ROOT / ".env")
load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://copilot:copilot@localhost:5432/financial_copilot",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    TOKEN_ENCRYPTION_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "")
    DEFAULT_USER_ID = int(os.getenv("DEFAULT_USER_ID", "1"))
    DEFAULT_USER_EMAIL = os.getenv("DEFAULT_USER_EMAIL", "me@localhost")
    FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")

    # Optional shared password for self-hosted single-container deploys.
    # When unset/empty, the API stays open (local docker-compose / Vite proxy).
    APP_PASSWORD = os.getenv("APP_PASSWORD", "")

    # Optional URL prefix when a proxy passes /money/... through (no SCRIPT_NAME strip).
    # Empty keeps the app at the origin root. Example: BASE_PATH=/money
    BASE_PATH = os.getenv("BASE_PATH", "")

    # Built SPA directory for production image; empty disables SPA serving.
    STATIC_FOLDER = os.getenv("STATIC_FOLDER", "")

    # Trust reverse-proxy headers (X-Forwarded-For/Proto/Host).
    # x_prefix defaults to 0: this proxy passes the prefix in PATH already.
    PROXY_FIX_X_FOR = int(os.getenv("PROXY_FIX_X_FOR", "1"))
    PROXY_FIX_X_PROTO = int(os.getenv("PROXY_FIX_X_PROTO", "1"))
    PROXY_FIX_X_HOST = int(os.getenv("PROXY_FIX_X_HOST", "1"))
    PROXY_FIX_X_PREFIX = int(os.getenv("PROXY_FIX_X_PREFIX", "0"))
    PROXY_FIX_X_PORT = int(os.getenv("PROXY_FIX_X_PORT", "1"))

    PLAID_CLIENT_ID = os.getenv("PLAID_CLIENT_ID", "")
    PLAID_SECRET = os.getenv("PLAID_SECRET", "")
    PLAID_ENV = os.getenv("PLAID_ENV", "sandbox")
    PLAID_PRODUCTS = [
        p.strip()
        for p in os.getenv("PLAID_PRODUCTS", "transactions").split(",")
        if p.strip()
    ]
    # Requested only when the institution supports them (won't block banks like CIT).
    PLAID_OPTIONAL_PRODUCTS = [
        p.strip()
        for p in os.getenv("PLAID_OPTIONAL_PRODUCTS", "investments").split(",")
        if p.strip()
    ]
    PLAID_COUNTRY_CODES = [
        c.strip()
        for c in os.getenv("PLAID_COUNTRY_CODES", "US").split(",")
        if c.strip()
    ]
    PLAID_REDIRECT_URI = os.getenv("PLAID_REDIRECT_URI") or None
    PLAID_WEBHOOK_URL = os.getenv("PLAID_WEBHOOK_URL") or None
    # Max transaction history to request on newly Linked Items (1–730). Default 730 (~24 mo).
    PLAID_TRANSACTIONS_DAYS_REQUESTED = int(os.getenv("PLAID_TRANSACTIONS_DAYS_REQUESTED", "730"))
