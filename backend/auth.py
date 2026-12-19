"""Authentication, password hashing, JWT tokens, and RBAC permission helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import Depends, HTTPException, Request, status

ROOT_DIR = Path(__file__).resolve().parent.parent
VALID_ROLES = ("admin", "organisation", "employee", "couple", "guest")

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "admin": [
        "platform:all",
        "users:manage",
        "organisations:manage",
        "settings:manage",
        "weddings:all",
        "seating:solve",
        "support:all",
        "activities:view",
    ],
    "organisation": [
        "org:manage",
        "weddings:org",
        "calendar:org",
        "employees:manage",
        "seating:solve",
        "support:org",
    ],
    "employee": [
        "weddings:assigned",
        "schedule:view",
        "seating:solve",
        "support:assigned",
    ],
    "couple": [
        "wedding:own",
        "guests:manage",
        "seating:solve_own",
        "support:own_wedding",
    ],
    "guest": [
        "invitation:own",
        "seat:own",
        "support:own_tickets",
    ],
}


def load_dotenv_into_env() -> None:
    """Load key=value pairs from project .env file into os.environ (without overwriting existing vars)."""
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv_into_env()


def _get_jwt_secret() -> bytes:
    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    secret = (
        os.environ.get("SHUNYA_JWT_SECRET", "").strip()
        or os.environ.get("JWT_SECRET_KEY", "").strip()
    )
    if app_env != "development":
        if not secret or secret == "shunya-default-dev-secret-2026" or len(secret) < 32:
            raise RuntimeError(
                "Refusing to sign or verify legacy JWT outside development without an explicit "
                "SHUNYA_JWT_SECRET or JWT_SECRET_KEY (>= 32 chars)."
            )
    if not secret:
        secret = "shunya-default-dev-secret-2026"
    return secret.encode("utf-8")


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random salt."""
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        120_000,
    )
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        scheme, salt_hex, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt=salt_hex)
        return hmac.compare_digest(candidate, stored_hash)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def create_access_token(
    user_id: int,
    email: str,
    role: str,
    expires_in_seconds: int = 86_400,
) -> str:
    """Create an HS256 signed JWT access token."""
    header = {"alg": "HS256", "typ": "JWT"}
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + expires_in_seconds,
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    sig = hmac.new(_get_jwt_secret(), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and verify an HS256 JWT token."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        signing_input = f"{parts[0]}.{parts[1]}"
        expected_sig = hmac.new(
            _get_jwt_secret(), signing_input.encode("ascii"), hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(parts[2])
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def _extract_bearer_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return None


def get_current_user(request: Request) -> dict[str, Any]:
    """FastAPI dependency returning the authenticated user record or raising 401."""
    from .db import get_db_connection

    token = _extract_bearer_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )
    payload = decode_access_token(token)
    user_id = int(payload["sub"])
    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, u.organisation_id,
                   u.active, u.phone, u.created_at, o.name AS organisation_name
            FROM users u
            LEFT JOIN organisations o ON o.id = u.organisation_id
            WHERE u.id = ?
            """,
            (user_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    user = dict(row)
    if not user["active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account has been deactivated by an administrator.",
        )
    user["permissions"] = ROLE_PERMISSIONS.get(user["role"], [])
    return user


def get_optional_user(request: Request) -> Optional[dict[str, Any]]:
    """Return current user if a valid Bearer token is present, else None."""
    token = _extract_bearer_token(request)
    if not token:
        return None
    try:
        return get_current_user(request)
    except HTTPException:
        return None


def require_roles(*allowed_roles: str) -> Callable[..., dict[str, Any]]:
    """FastAPI dependency factory enforcing role membership."""

    def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied. Role '{user['role']}' is not authorised for this resource "
                    f"(requires one of: {', '.join(allowed_roles)})."
                ),
            )
        return user

    return _checker


def can_access_wedding(conn: Any, user: dict[str, Any], wedding_id: int) -> bool:
    """Verify strict object-level authorisation for a wedding."""
    role = user["role"]
    if role == "admin":
        return True
    wedding = conn.execute(
        "SELECT id, organisation_id, couple_user_id FROM weddings WHERE id = ?",
        (wedding_id,),
    ).fetchone()
    if not wedding:
        return False
    if role == "organisation":
        return wedding["organisation_id"] == user.get("organisation_id")
    if role == "couple":
        return wedding["couple_user_id"] == user["id"]
    if role == "employee":
        assigned = conn.execute(
            "SELECT 1 FROM employee_assignments WHERE wedding_id = ? AND employee_user_id = ? LIMIT 1",
            (wedding_id, user["id"]),
        ).fetchone()
        return assigned is not None
    if role == "guest":
        linked = conn.execute(
            "SELECT 1 FROM guest_links WHERE wedding_id = ? AND user_id = ? LIMIT 1",
            (wedding_id, user["id"]),
        ).fetchone()
        return linked is not None
    return False


def can_access_ticket(conn: Any, user: dict[str, Any], ticket: dict[str, Any]) -> bool:
    """Verify strict object-level authorisation for a support ticket."""
    role = user["role"]
    if role == "admin":
        return True
    if role == "guest":
        return ticket["guest_user_id"] == user["id"]
    if role == "couple":
        w = conn.execute(
            "SELECT couple_user_id FROM weddings WHERE id = ?", (ticket["wedding_id"],)
        ).fetchone()
        return bool(w and w["couple_user_id"] == user["id"])
    if role == "employee":
        if ticket.get("assigned_employee_id") == user["id"]:
            return True
        return can_access_wedding(conn, user, ticket["wedding_id"])
    if role == "organisation":
        return can_access_wedding(conn, user, ticket["wedding_id"])
    return False
