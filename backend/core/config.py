"""Environment-driven application configuration for Shunya SaaS (Phase C)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
_IS_AWS_LAMBDA = bool(os.environ.get("AWS_LAMBDA_FUNCTION_NAME") or os.environ.get("AWS_EXECUTION_ENV"))
_CUSTOM_DATA_DIR = os.environ.get("SHUNYA_DATA_DIR", "").strip()
DATA_DIR = (
    Path(_CUSTOM_DATA_DIR)
    if _CUSTOM_DATA_DIR
    else (Path("/tmp/shunya_data") if _IS_AWS_LAMBDA else ROOT_DIR / "data")
)
DEFAULT_SAAS_DB_PATH = DATA_DIR / "shunya_saas.db"
_DEV_FALLBACK_JWT_SECRET = "shunya-dev-only-jwt-secret-change-me-in-production-64bytes-min"


def load_dotenv_file(env_path: Path | None = None) -> None:
    """Load key=value entries from .env into os.environ without overwriting existing process vars."""
    target = env_path or (ROOT_DIR / ".env")
    if not target.exists():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv_file()


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


_DEFAULT_DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]


def get_allowed_origins() -> list[str]:
    """Return explicit CORS and WebSocket allowed origins from CORS_ALLOW_ORIGINS."""
    raw = os.environ.get("CORS_ALLOW_ORIGINS", "").strip()
    if raw:
        return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return list(_DEFAULT_DEV_ORIGINS)


@dataclass(frozen=True)
class Settings:
    """Typed runtime settings loaded strictly from environment variables."""

    app_env: str
    database_url: str
    otp_provider: str
    otp_expiry_minutes: int
    otp_max_attempts: int
    access_token_minutes: int
    refresh_token_days: int
    invitation_expiry_hours: int
    password_reset_minutes: int
    jwt_secret_key: str = _DEV_FALLBACK_JWT_SECRET
    refresh_cookie_name: str = "shunya_refresh_token"
    cookie_secure: bool = False
    otp_resend_cooldown_seconds: int = 30
    otp_max_requests_per_hour: int = 5
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    password_reset_max_per_hour: int = 5
    public_app_url: str = ""
    email_provider: str = "console"
    email_from: str = "no-reply@shunya.local"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: int = 10
    aws_ses_region: str = ""
    initial_admin_email: str | None = None
    initial_admin_password: str | None = None
    initial_admin_name: str = "Shunya Platform Admin"
    # Distributed & Cloud Architecture Settings (all optional, local defaults preserved)
    runtime_backend: str = "local"  # "local" | "dynamodb"
    queue_backend: str = "local"  # "local" | "sqs"
    redis_url: str = ""
    redis_strict_mode: bool = False
    aws_region: str = "ap-south-1"
    dynamodb_table_name: str = "shunya-runtime"
    dynamodb_endpoint_url: str = ""
    dynamodb_ttl_seconds: int = 86400
    s3_overflow_bucket: str = ""
    sqs_queue_url: str = ""
    sqs_dlq_url: str = ""
    sqs_endpoint_url: str = ""
    sqs_visibility_timeout_seconds: int = 120
    sqs_wait_time_seconds: int = 10
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800
    qr_checkin_ttl_hours: int = 72
    log_json: bool = False

    def validate_startup_safety(self) -> None:
        """Fail fast if unsafe development settings are enabled outside development."""
        if self.app_env != "development" and self.otp_provider.lower() == "console":
            raise RuntimeError(
                "Refusing to start: console OTP delivery is strictly forbidden when APP_ENV != 'development'."
            )
        if self.app_env != "development" and (
            not self.jwt_secret_key
            or self.jwt_secret_key == _DEV_FALLBACK_JWT_SECRET
            or len(self.jwt_secret_key) < 32
        ):
            raise RuntimeError(
                "Refusing to start: JWT_SECRET_KEY must be explicitly set (>= 32 chars) outside development."
            )


def get_settings() -> Settings:
    """Build current settings snapshot from environment variables."""
    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    default_db_url = f"sqlite:///{DEFAULT_SAAS_DB_PATH.as_posix()}"
    database_url = os.environ.get("DATABASE_URL", default_db_url).strip() or default_db_url
    otp_provider = os.environ.get(
        "OTP_PROVIDER", "console" if app_env == "development" else "email"
    ).strip().lower()
    jwt_secret_key = os.environ.get("JWT_SECRET_KEY", "").strip()
    if not jwt_secret_key and app_env == "development":
        jwt_secret_key = _DEV_FALLBACK_JWT_SECRET

    default_public_url = "http://127.0.0.1:5173" if app_env == "development" else ""
    public_app_url = (
        os.environ.get("PUBLIC_APP_URL", default_public_url).strip().rstrip("/")
    )
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = max(1, int(os.environ.get("SMTP_PORT", "587")))
    default_email_provider = (
        "smtp" if smtp_host else ("console" if app_env == "development" else "disabled")
    )
    email_provider = os.environ.get("EMAIL_PROVIDER", default_email_provider).strip().lower()
    email_from = os.environ.get("EMAIL_FROM", "no-reply@shunya.local").strip() or "no-reply@shunya.local"
    smtp_username = os.environ.get("SMTP_USERNAME", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "").strip()
    smtp_use_ssl = _parse_bool(os.environ.get("SMTP_USE_SSL"), default=(smtp_port == 465))
    smtp_use_tls = _parse_bool(os.environ.get("SMTP_USE_TLS"), default=(not smtp_use_ssl))
    smtp_timeout_seconds = max(2, int(os.environ.get("SMTP_TIMEOUT_SECONDS", "10")))
    aws_ses_region = os.environ.get("AWS_SES_REGION", os.environ.get("AWS_REGION", "")).strip()

    initial_admin_email = os.environ.get("INITIAL_ADMIN_EMAIL", "").strip() or None
    initial_admin_password = os.environ.get("INITIAL_ADMIN_PASSWORD", "").strip() or None
    initial_admin_name = (
        os.environ.get("INITIAL_ADMIN_NAME", "Shunya Platform Admin").strip()
        or "Shunya Platform Admin"
    )
    runtime_backend = os.environ.get("RUNTIME_BACKEND", "local").strip().lower() or "local"
    if runtime_backend not in {"local", "dynamodb"}:
        runtime_backend = "local"
    queue_backend = os.environ.get("QUEUE_BACKEND", "local").strip().lower() or "local"
    if queue_backend not in {"local", "sqs"}:
        queue_backend = "local"
    redis_url = os.environ.get("REDIS_URL", "").strip()
    redis_strict_mode = _parse_bool(os.environ.get("REDIS_STRICT_MODE"), default=False)
    aws_region = (
        os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "ap-south-1")).strip()
        or "ap-south-1"
    )
    dynamodb_table_name = os.environ.get("DYNAMODB_TABLE_NAME", "shunya-runtime").strip() or "shunya-runtime"
    dynamodb_endpoint_url = os.environ.get("DYNAMODB_ENDPOINT_URL", "").strip()
    dynamodb_ttl_seconds = max(300, int(os.environ.get("DYNAMODB_TTL_SECONDS", "86400")))
    s3_overflow_bucket = os.environ.get("S3_OVERFLOW_BUCKET", "").strip()
    sqs_queue_url = os.environ.get("SQS_QUEUE_URL", "").strip()
    sqs_dlq_url = os.environ.get("SQS_DLQ_URL", "").strip()
    sqs_endpoint_url = os.environ.get("SQS_ENDPOINT_URL", "").strip()
    sqs_visibility_timeout_seconds = max(15, int(os.environ.get("SQS_VISIBILITY_TIMEOUT_SECONDS", "120")))
    sqs_wait_time_seconds = max(1, min(20, int(os.environ.get("SQS_WAIT_TIME_SECONDS", "10"))))
    db_pool_size = max(1, int(os.environ.get("DB_POOL_SIZE", "10")))
    db_max_overflow = max(0, int(os.environ.get("DB_MAX_OVERFLOW", "20")))
    db_pool_timeout = max(5, int(os.environ.get("DB_POOL_TIMEOUT", "30")))
    db_pool_recycle = max(60, int(os.environ.get("DB_POOL_RECYCLE", "1800")))
    qr_checkin_ttl_hours = max(1, int(os.environ.get("QR_CHECKIN_TTL_HOURS", "72")))
    log_json = _parse_bool(os.environ.get("SHUNYA_LOG_JSON"), default=(app_env != "development"))

    return Settings(
        app_env=app_env,
        database_url=database_url,
        otp_provider=otp_provider,
        otp_expiry_minutes=max(1, int(os.environ.get("OTP_EXPIRY_MINUTES", "5"))),
        otp_max_attempts=max(1, int(os.environ.get("OTP_MAX_ATTEMPTS", "5"))),
        access_token_minutes=max(1, int(os.environ.get("ACCESS_TOKEN_MINUTES", "15"))),
        refresh_token_days=max(1, int(os.environ.get("REFRESH_TOKEN_DAYS", "7"))),
        invitation_expiry_hours=max(1, int(os.environ.get("INVITATION_EXPIRY_HOURS", "72"))),
        password_reset_minutes=max(5, int(os.environ.get("PASSWORD_RESET_MINUTES", "30"))),
        jwt_secret_key=jwt_secret_key,
        refresh_cookie_name=os.environ.get("REFRESH_COOKIE_NAME", "shunya_refresh_token").strip()
        or "shunya_refresh_token",
        cookie_secure=_parse_bool(os.environ.get("COOKIE_SECURE"), default=(app_env != "development")),
        otp_resend_cooldown_seconds=max(0, int(os.environ.get("OTP_RESEND_COOLDOWN_SECONDS", "30"))),
        otp_max_requests_per_hour=max(1, int(os.environ.get("OTP_MAX_REQUESTS_PER_HOUR", "5"))),
        max_failed_logins=max(1, int(os.environ.get("MAX_FAILED_LOGINS", "5"))),
        lockout_minutes=max(1, int(os.environ.get("LOCKOUT_MINUTES", "15"))),
        password_reset_max_per_hour=max(1, int(os.environ.get("PASSWORD_RESET_MAX_PER_HOUR", "5"))),
        public_app_url=public_app_url,
        email_provider=email_provider,
        email_from=email_from,
        smtp_host=smtp_host,
        smtp_port=smtp_port,
        smtp_username=smtp_username,
        smtp_password=smtp_password,
        smtp_use_tls=smtp_use_tls,
        smtp_use_ssl=smtp_use_ssl,
        smtp_timeout_seconds=smtp_timeout_seconds,
        aws_ses_region=aws_ses_region,
        initial_admin_email=initial_admin_email,
        initial_admin_password=initial_admin_password,
        initial_admin_name=initial_admin_name,
        runtime_backend=runtime_backend,
        queue_backend=queue_backend,
        redis_url=redis_url,
        redis_strict_mode=redis_strict_mode,
        aws_region=aws_region,
        dynamodb_table_name=dynamodb_table_name,
        dynamodb_endpoint_url=dynamodb_endpoint_url,
        dynamodb_ttl_seconds=dynamodb_ttl_seconds,
        s3_overflow_bucket=s3_overflow_bucket,
        sqs_queue_url=sqs_queue_url,
        sqs_dlq_url=sqs_dlq_url,
        sqs_endpoint_url=sqs_endpoint_url,
        sqs_visibility_timeout_seconds=sqs_visibility_timeout_seconds,
        sqs_wait_time_seconds=sqs_wait_time_seconds,
        db_pool_size=db_pool_size,
        db_max_overflow=db_max_overflow,
        db_pool_timeout=db_pool_timeout,
        db_pool_recycle=db_pool_recycle,
        qr_checkin_ttl_hours=qr_checkin_ttl_hours,
        log_json=log_json,
    )
