import os
from urllib.parse import urlparse


class Config:
    APP_ENV = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "production")).lower()
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-only-change-me-too")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "sqlite:///healthbridge.db"
    ).replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_ACCESS_TOKEN_EXPIRES = 900
    JWT_REFRESH_TOKEN_EXPIRES = 2592000
    CORS_ORIGINS = [origin.strip() for origin in os.getenv(
        "FRONTEND_ORIGIN", "http://localhost:5173"
    ).split(",") if origin.strip()]
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024

    @classmethod
    def validate(cls, app):
        if app.config.get("APP_ENV") != "production":
            return
        if app.config["SECRET_KEY"] in {"dev-only-change-me", ""}:
            raise RuntimeError("SECRET_KEY must be set to a unique production secret.")
        if app.config["JWT_SECRET_KEY"] in {"dev-only-change-me-too", ""}:
            raise RuntimeError("JWT_SECRET_KEY must be set to a unique production secret.")
        if not app.config["SQLALCHEMY_DATABASE_URI"].startswith(("postgresql://", "postgresql+")):
            raise RuntimeError("Production must use PostgreSQL, not the local SQLite fallback.")
        if not app.config["CORS_ORIGINS"] or "*" in app.config["CORS_ORIGINS"]:
            raise RuntimeError("Production CORS must list explicit frontend origins.")
        if app.config["RATELIMIT_STORAGE_URI"] == "memory://":
            raise RuntimeError("Production rate limits require shared Redis or another shared store.")
        for name in (
            "STRIPE_SECRET_KEY",
            "STRIPE_WEBHOOK_SECRET",
            "STRIPE_SUCCESS_URL",
            "STRIPE_CANCEL_URL",
        ):
            if not os.getenv(name, "").strip():
                raise RuntimeError(f"{name} must be configured before production startup.")
        email_provider = os.getenv("EMAIL_PROVIDER", "").strip().lower()
        if email_provider not in {"resend", "sendgrid", "mailgun"}:
            raise RuntimeError("EMAIL_PROVIDER must be configured as resend, sendgrid, or mailgun in production.")
        if not os.getenv("EMAIL_API_KEY", "").strip() or not os.getenv("EMAIL_FROM", "").strip():
            raise RuntimeError("EMAIL_API_KEY and EMAIL_FROM are required for production email.")
        if email_provider == "mailgun" and not os.getenv("MAILGUN_DOMAIN", "").strip():
            raise RuntimeError("MAILGUN_DOMAIN is required for Mailgun.")
        for name in ("STRIPE_SUCCESS_URL", "STRIPE_CANCEL_URL"):
            if urlparse(os.environ[name]).scheme != "https":
                raise RuntimeError(f"{name} must use HTTPS in production.")
