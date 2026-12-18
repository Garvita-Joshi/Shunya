"""Phase C2.5 Integration Tests: /api/v1/auth mounted on real backend.app alongside existing APIs."""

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

from backend.app import app
from backend.core.config import ROOT_DIR
from backend.core.database import build_engine, build_session_factory, get_db
from backend.services.otp_provider import InMemoryOTPProvider, set_otp_provider_override


@pytest.fixture()
def live_app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "c2_5_integration.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "console")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")

    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    session_factory = build_session_factory(engine)
    otp_spy = InMemoryOTPProvider()
    set_otp_provider_override(otp_spy)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    yield client, session_factory, otp_spy

    app.dependency_overrides.pop(get_db, None)
    set_otp_provider_override(None)
    engine.dispose()


def test_real_app_exposes_v1_auth_and_preserves_existing_solver_apis(live_app_client) -> None:
    client, session_factory, _ = live_app_client

    # Existing health and Phase 1 solver routes continue working cleanly
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    scenarios = client.get("/api/phase1/scenarios")
    assert scenarios.status_code == 200
    assert len(scenarios.json()["scenarios"]) >= 7

    # Legacy /api/v1/auth/admin/login is removed (catch-all SPA GET route returns 405 on unknown POST)
    assert (
        client.post(
            "/api/v1/auth/admin/login",
            json={"email": "ops@shunya.test", "password": "OpsPassword123"},
        ).status_code
        in (404, 405)
    )

    # Organisation self-registration works on real app without org_code, logs in immediately as APPROVED
    org_reg = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Pink City Planners",
            "org_code": "PCP",
            "owner_name": "Kavita Mehta",
            "email": "kavita@pcp.test",
            "password": "OrgStrong123",
            "city": "Jaipur",
        },
    )
    assert org_reg.status_code == 201
    assert org_reg.json()["organisation"]["approval_status"] == "APPROVED"
    token = org_reg.json()["access_token"]
    assert token

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "kavita@pcp.test"

    # Bride / Groom direct sign up + sign in also works on the real app
    couple_reg = client.post(
        "/api/v1/auth/couple/register",
        json={
            "role": "groom",
            "full_name": "Rohan Malhotra",
            "email": "rohan@pcp-couple.test",
            "password": "rohan123",
            "wedding_title": "Rohan & Tara Jaipur",
        },
    )
    assert couple_reg.status_code == 201
    assert couple_reg.json()["user"]["role"] == "groom"
    assert couple_reg.json()["wedding_id"] is not None
