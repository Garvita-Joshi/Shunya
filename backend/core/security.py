"""Cryptographic primitives: Argon2id passwords, hashed tokens/OTPs, JWT access tokens, cookies."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Response

from .config import Settings, get_settings

# Argon2id with strong defaults (argon2-cffi Type.ID)
_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
)

_PASSWORD_UPPER = re.compile(r"[A-Z]")
_PASSWORD_LOWER = re.compile(r"[a-z]")
_PASSWORD_DIGIT = re.compile(r"\d")


def validate_password_strength(password: str) -> None:
    """Validate password complexity for password-based roles."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must be at most 128 characters long.")
    if not (_PASSWORD_UPPER.search(password) and _PASSWORD_LOWER.search(password) and _PASSWORD_DIGIT.search(password)):
        raise ValueError(
            "Password must contain at least one uppercase letter, one lowercase letter, and one digit."
        )


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Verify a plaintext password against an Argon2id hash safely."""
    if not password or not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def generate_secure_token(num_bytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure random token."""
    return secrets.token_urlsafe(num_bytes)


def generate_access_code(prefix: str) -> str:
    """Generate a readable, high-entropy single-use wedding access code."""
    clean_prefix = re.sub(r"[^A-Z0-9]", "", prefix.upper())[:8] or "SHUNYA"
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{clean_prefix}-{part1}-{part2}"


def generate_otp_code(length: int = 6) -> str:
    """Generate a cryptographically secure numeric OTP."""
    bound = 10**length
    return f"{secrets.randbelow(bound):0{length}d}"


def hash_secret_value(raw_value: str) -> str:
    """Deterministic SHA-256 hex digest for high-entropy tokens and access codes."""
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def hash_otp_code(destination: str, purpose: str, otp_code: str, settings: Settings | None = None) -> str:
    """Keyed HMAC-SHA256 digest for short numeric OTP codes (never stored in plaintext)."""
    cfg = settings or get_settings()
    msg = f"{destination.strip().lower()}|{purpose.strip().lower()}|{otp_code.strip()}".encode("utf-8")
    return hmac.new(cfg.jwt_secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def create_access_token(
    *,
    user_id: int,
    role_code: str,
    token_version: int,
    organisation_id: int | None = None,
    settings: Settings | None = None,
) -> tuple[str, int]:
    """Issue a short-lived HS256 JWT access token and return (token, expires_in_seconds)."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=cfg.access_token_minutes)
    exp = now + expires_delta

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role_code,
        "org_id": organisation_id,
        "tv": token_version,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    encoded = jwt.encode(payload, cfg.jwt_secret_key, algorithm="HS256")
    return encoded, int(expires_delta.total_seconds())


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Decode and validate an access JWT. Raises jwt.PyJWTError on invalid/expired token."""
    cfg = settings or get_settings()
    payload = jwt.decode(token, cfg.jwt_secret_key, algorithms=["HS256"])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def set_refresh_cookie(
    response: Response,
    raw_refresh_token: str,
    settings: Settings | None = None,
) -> None:
    """Attach the opaque refresh token as an HttpOnly SameSite=Lax cookie."""
    cfg = settings or get_settings()
    response.set_cookie(
        key=cfg.refresh_cookie_name,
        value=raw_refresh_token,
        max_age=cfg.refresh_token_days * 86400,
        httponly=True,
        secure=cfg.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
    )


def clear_refresh_cookie(response: Response, settings: Settings | None = None) -> None:
    """Clear the refresh cookie on logout or revoked session."""
    cfg = settings or get_settings()
    response.delete_cookie(
        key=cfg.refresh_cookie_name,
        httponly=True,
        secure=cfg.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
    )
