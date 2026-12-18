"""Environment-driven application configuration for Shunya SaaS (Phase C2.1)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT_DIR / "data"
DEFAULT_SAAS_DB_PATH = DATA_DIR / "shunya_saas.db"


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

    def validate_startup_safety(self) -> None:
        """Fail fast if unsafe development settings are enabled outside development."""
        if self.app_env != "development" and self.otp_provider.lower() == "console":
            raise RuntimeError(
                "Refusing to start: console OTP delivery is strictly forbidden when APP_ENV != 'development'."
            )


def get_settings() -> Settings:
    """Build current settings snapshot from environment variables."""
    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    default_db_url = f"sqlite:///{DEFAULT_SAAS_DB_PATH.as_posix()}"
    database_url = os.environ.get("DATABASE_URL", default_db_url).strip() or default_db_url
    otp_provider = os.environ.get(
        "OTP_PROVIDER", "console" if app_env == "development" else "email"
    ).strip().lower()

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
    )
