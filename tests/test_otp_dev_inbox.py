"""Verify development OTP inbox lookup, 10-digit phone variant login, and production 404 guard."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import app  # noqa: E402
from backend.core.config import ROOT_DIR  # noqa: E402
from backend.core.database import build_engine, build_session_factory, get_db  # noqa: E402
from backend.models import User, seed_roles_and_permissions  # noqa: E402
from backend.services.otp_provider import set_otp_provider_override  # noqa: E402


@pytest.fixture()
def otp_dev_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "otp_dev.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "console")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("OTP_MAX_REQUESTS_PER_HOUR", "50")

    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    session_factory = build_session_factory(engine)
    set_otp_provider_override(None)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        db.add(User(phone="+919800001111", full_name="Ananya", role_id=roles["bride"].id, is_active=True))
        db.commit()

    yield client, monkeypatch

    app.dependency_overrides.pop(get_db, None)
    set_otp_provider_override(None)
    engine.dispose()


def test_console_otp_flow_and_dev_latest_endpoint(otp_dev_env) -> None:
    client, monkeypatch = otp_dev_env

    # Request OTP using 10-digit form for seeded +91 user
    req = client.post(
        "/api/v1/auth/otp/request",
        json={"destination": "9800001111", "channel": "sms", "purpose": "otp_login"},
    )
    assert req.status_code == 200
    assert "code" not in req.json()

    # Dev inbox returns code cleanly for either 10-digit or +91 lookup
    dev = client.get("/api/v1/auth/dev-otp/latest", params={"destination": "+919800001111", "channel": "sms"})
    assert dev.status_code == 200
    payload = dev.json()
    assert payload["available"] is True
    assert len(payload["code"]) == 6

    # Login completes cleanly using the 10-digit phone and received OTP
    login = client.post(
        "/api/v1/auth/otp/login",
        json={"destination": "9800001111", "channel": "sms", "otp_code": payload["code"]},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "bride"

    # Production / non-console environment strictly returns 404 on dev-otp/latest
    monkeypatch.setenv("OTP_PROVIDER", "sms")
    assert client.get("/api/v1/auth/dev-otp/latest", params={"destination": "+919800001111", "channel": "sms"}).status_code == 404

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 40)
    assert client.get("/api/v1/auth/dev-otp/latest", params={"destination": "+919800001111", "channel": "sms"}).status_code == 404
