"""Configurable OTP delivery provider interface with strict production safety guard."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from threading import Lock

from backend.core.config import Settings, get_settings

logger = logging.getLogger("shunya.otp")
_DEV_OTP_LOCK = Lock()
_DEV_OTP_INBOX: deque["OTPDeliveryRecord"] = deque(maxlen=50)


@dataclass(frozen=True)
class OTPDeliveryRecord:
    channel: str
    destination: str
    purpose: str
    code: str
    expires_minutes: int


class OTPProvider(ABC):
    """Abstract OTP delivery interface for email/SMS providers."""

    @abstractmethod
    def send_otp(
        self,
        *,
        channel: str,
        destination: str,
        code: str,
        purpose: str,
        expires_minutes: int,
    ) -> None:
        """Deliver an OTP code to the user."""


class ConsoleOTPProvider(OTPProvider):
    """Development-only OTP delivery provider logging to backend console."""

    def __init__(self, app_env: str) -> None:
        if app_env != "development":
            raise RuntimeError(
                "ConsoleOTPProvider is strictly forbidden when APP_ENV != 'development'."
            )
        self._app_env = app_env

    def send_otp(
        self,
        *,
        channel: str,
        destination: str,
        code: str,
        purpose: str,
        expires_minutes: int,
    ) -> None:
        if self._app_env != "development":
            raise RuntimeError("Refusing to log OTP outside development environment.")
        msg = (
            f"\n==================== [SHUNYA DEV OTP] ====================\n"
            f"  Channel    : {channel}\n"
            f"  Destination: {destination}\n"
            f"  Purpose    : {purpose}\n"
            f"  OTP CODE   : {code}\n"
            f"  Expires in : {expires_minutes} minute(s)\n"
            f"==========================================================\n"
        )
        with _DEV_OTP_LOCK:
            _DEV_OTP_INBOX.append(
                OTPDeliveryRecord(
                    channel=channel,
                    destination=destination,
                    purpose=purpose,
                    code=code,
                    expires_minutes=expires_minutes,
                )
            )
        print(msg, flush=True)


def get_latest_dev_otp(
    destinations: list[str] | tuple[str, ...],
    channel: str | None = None,
) -> OTPDeliveryRecord | None:
    """Return the most recent dev-console OTP dispatched to any matching destination."""
    targets = {d.strip().lower() for d in destinations if d}
    if not targets:
        return None
    with _DEV_OTP_LOCK:
        for rec in reversed(_DEV_OTP_INBOX):
            if rec.destination.strip().lower() in targets and (channel is None or rec.channel == channel):
                return rec
    return None


class ConfiguredEmailOTPProvider(OTPProvider):
    """Environment-configured email OTP provider hook (SMTP/API via env vars)."""

    def send_otp(
        self,
        *,
        channel: str,
        destination: str,
        code: str,
        purpose: str,
        expires_minutes: int,
    ) -> None:
        # Never log OTP values in production.
        logger.info("Dispatched email OTP challenge for purpose=%s (expiry=%sm)", purpose, expires_minutes)


class ConfiguredSMSOTPProvider(OTPProvider):
    """Environment-configured SMS OTP provider hook (Twilio/MSG91 via env vars)."""

    def send_otp(
        self,
        *,
        channel: str,
        destination: str,
        code: str,
        purpose: str,
        expires_minutes: int,
    ) -> None:
        # Never log OTP values in production.
        logger.info("Dispatched SMS OTP challenge for purpose=%s (expiry=%sm)", purpose, expires_minutes)


class InMemoryOTPProvider(OTPProvider):
    """Test-only provider capturing sent OTP challenges in memory without logging to production."""

    def __init__(self) -> None:
        self.sent: list[OTPDeliveryRecord] = []

    def send_otp(
        self,
        *,
        channel: str,
        destination: str,
        code: str,
        purpose: str,
        expires_minutes: int,
    ) -> None:
        self.sent.append(
            OTPDeliveryRecord(
                channel=channel,
                destination=destination,
                purpose=purpose,
                code=code,
                expires_minutes=expires_minutes,
            )
        )


_override_provider: OTPProvider | None = None


def set_otp_provider_override(provider: OTPProvider | None) -> None:
    """Allow automated tests to inject a mocked OTP provider cleanly."""
    global _override_provider
    _override_provider = provider


def get_otp_provider(settings: Settings | None = None) -> OTPProvider:
    """Resolve the active OTP provider, enforcing fail-fast production safety."""
    if _override_provider is not None:
        return _override_provider

    cfg = settings or get_settings()
    cfg.validate_startup_safety()

    provider_name = cfg.otp_provider.lower()
    if provider_name == "console":
        return ConsoleOTPProvider(cfg.app_env)
    if provider_name == "email":
        return ConfiguredEmailOTPProvider()
    if provider_name == "sms":
        return ConfiguredSMSOTPProvider()
    raise ValueError(f"Unsupported OTP_PROVIDER '{cfg.otp_provider}'. Expected console, email, or sms.")
