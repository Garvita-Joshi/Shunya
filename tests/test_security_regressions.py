"""Security regression tests for OpenAPI, auth/RBAC, session/job binding, WebSockets, and prod hardening."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import app  # noqa: E402
from backend.auth import _get_jwt_secret, hash_password as legacy_hash_password  # noqa: E402
from backend.core.bootstrap import _ensure_guest_profile_columns  # noqa: E402
from backend.core.config import ROOT_DIR, get_settings  # noqa: E402
from backend.core.database import build_engine, build_session_factory, get_db  # noqa: E402
from backend.core.security import hash_password  # noqa: E402
from backend.db import init_and_seed_db, set_db_path  # noqa: E402
from backend.models import Organisation, User, seed_roles_and_permissions  # noqa: E402
from backend.services.dev_seed import disable_dev_test_accounts_outside_dev, seed_dev_test_accounts  # noqa: E402
from backend.services.redis_runtime import result_cache  # noqa: E402


@pytest.fixture()
def sec_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "security_reg.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")

    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    _ensure_guest_profile_columns(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as db:
        seed_roles_and_permissions(db)
        db.commit()

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    import backend.core.database as db_core

    orig_engine = db_core._default_engine
    orig_sf = db_core._default_session_factory
    db_core._default_engine = engine
    db_core._default_session_factory = session_factory
    app.dependency_overrides[get_db] = _override_db
    result_cache.clear()
    client = TestClient(app)

    yield client, session_factory

    app.dependency_overrides.pop(get_db, None)
    db_core._default_engine = orig_engine
    db_core._default_session_factory = orig_sf
    engine.dispose()


def _h(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def test_openapi_schema_200_and_org_employee_status_endpoint(sec_env) -> None:
    client, _ = sec_env

    # /openapi.json must return 200 without ForwardRef Pydantic errors
    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    assert "/api/v1/org/employees/{employee_user_id}/status" in spec.json()["paths"]

    # Register org, create employee, and toggle status via UserStatusRequest + set_user_active_status
    org_tok = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Status Check Org",
            "org_code": "SCO",
            "owner_name": "Meera",
            "email": "meera@sco.test",
            "password": "OrgPassword123",
        },
    ).json()["access_token"]
    emp_id = client.post(
        "/api/v1/org/employees",
        headers=_h(org_tok),
        json={"full_name": "Staff One", "email": "staff1@sco.test", "password": "EmpPassword123"},
    ).json()["employee"]["user_id"]

    res = client.post(
        f"/api/v1/org/employees/{emp_id}/status",
        headers=_h(org_tok),
        json={"is_active": False},
    )
    assert res.status_code == 200
    assert res.json()["employee"]["is_active"] is False


def test_private_endpoints_reject_unauthenticated_and_enforce_role_hierarchy(sec_env) -> None:
    client, _ = sec_env

    sample_problem = client.get("/api/phase1/scenarios").json()["scenarios"][0]["problem"]

    # 1. All private solver, runtime, cache, job, chatbot, and reallocation endpoints reject unauthenticated callers (401)
    unauth_calls = [
        ("POST", "/api/compare", {"problem": sample_problem}),
        ("POST", "/api/unexpected", {"problem": sample_problem, "current_assignments": {}, "count": 1}),
        ("POST", "/api/datasets/generate", {"num_guests": 10, "num_tables": 2, "table_capacity": 6}),
        ("POST", "/api/datasets/validate", {"problem": sample_problem}),
        ("POST", "/api/phase2/session/init", {"problem": sample_problem}),
        ("POST", "/api/phase2/session/sess-missing/event", {"event_type": "add_guests", "payload": {"count": 1}}),
        ("POST", "/api/phase2/session/sess-missing/reset", {}),
        ("POST", "/api/relationships/graph", {"problem": sample_problem}),
        ("POST", "/api/relationships/demo-seed", {"problem": sample_problem}),
        ("POST", "/api/explain/guest", {"problem": sample_problem, "assignments": {}, "guest_id": 1}),
        ("POST", "/api/explain/alternative", {"problem": sample_problem, "assignments": {}, "guest_id": 1, "target_table_id": 1}),
        ("POST", "/api/events/create", {"guest_count": 10, "table_count": 2}),
        ("POST", "/api/events/solve", {"problem": sample_problem}),
        ("GET", "/api/chatbot/status", None),
        ("POST", "/api/chatbot/command", {"message": "Table 1 heater broken", "problem": sample_problem}),
        ("POST", "/api/jobs/optimise", {"problem": sample_problem}),
        ("GET", "/api/jobs/job-missing", None),
        ("GET", "/api/runtime/status", None),
        ("POST", "/api/runtime/cache/clear", None),
    ]
    for method, path, body in unauth_calls:
        resp = client.request(method, path, json=body)
        assert resp.status_code == 401, f"Expected 401 for unauthenticated {method} {path}, got {resp.status_code}"

    # 2. Guest role receives 403 on planner/runtime/cache endpoints
    org_tok = client.post(
        "/api/v1/auth/organisation/register",
        json={"name": "Role Org", "org_code": "RLO", "owner_name": "Org", "email": "owner@rlo.test", "password": "OrgPassword123"},
    ).json()["access_token"]
    w_id = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_tok),
        json={"title": "RLO Wedding", "couple_names": "A & B", "start_date": "2026-12-20", "end_date": "2026-12-22"},
    ).json()["wedding"]["id"]
    g_code = client.post(
        f"/api/v1/org/weddings/{w_id}/invitations",
        headers=_h(org_tok),
        json={"invite_type": "guest", "intended_name": "Uncle", "intended_phone": "+919850000001"},
    ).json()["access_code"]
    guest_tok = client.post(
        "/api/v1/auth/guest/onboard",
        json={"access_code": g_code, "destination": "+919850000001", "channel": "sms", "password": "GuestPassword123"},
    ).json()["access_token"]

    assert client.post("/api/compare", headers=_h(guest_tok), json={"problem": sample_problem}).status_code == 403
    assert client.post("/api/phase2/session/init", headers=_h(guest_tok), json={"problem": sample_problem}).status_code == 403
    assert client.get("/api/runtime/status", headers=_h(guest_tok)).status_code == 403
    assert client.post("/api/runtime/cache/clear", headers=_h(guest_tok)).status_code == 403

    # 3. Standalone couple can run solver/session, but cannot flush server runtime cache or read runtime telemetry
    bride_tok = client.post(
        "/api/v1/auth/couple/register",
        json={"role": "bride", "full_name": "Ananya", "email": "ananya@selfcouple.test", "password": "BridePassword123"},
    ).json()["access_token"]
    assert client.post("/api/compare", headers=_h(bride_tok), json={"problem": sample_problem}).status_code == 200
    assert client.get("/api/runtime/status", headers=_h(bride_tok)).status_code == 403
    assert client.post("/api/runtime/cache/clear", headers=_h(bride_tok)).status_code == 403


def test_cross_tenant_session_job_and_websocket_isolation(sec_env) -> None:
    client, _ = sec_env

    org_a_res = client.post(
        "/api/v1/auth/organisation/register",
        json={"name": "Tenant A", "org_code": "TNA", "owner_name": "Owner A", "email": "a@tna.test", "password": "OrgPassword123"},
    )
    assert org_a_res.status_code == 201
    org_a_tok = org_a_res.json()["access_token"]
    org_b_res = client.post(
        "/api/v1/auth/organisation/register",
        json={"name": "Tenant B", "org_code": "TNB", "owner_name": "Owner B", "email": "b@tnb.test", "password": "OrgPassword123"},
    )
    assert org_b_res.status_code == 201
    org_b_tok = org_b_res.json()["access_token"]

    w_a = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_a_tok),
        json={"title": "Tenant A Wedding", "couple_names": "X & Y", "start_date": "2026-12-20", "end_date": "2026-12-22"},
    ).json()["wedding"]["id"]
    g_code = client.post(
        f"/api/v1/org/weddings/{w_a}/invitations",
        headers=_h(org_a_tok),
        json={"invite_type": "guest", "intended_name": "Guest A", "intended_phone": "+919860000001"},
    ).json()["access_code"]
    guest_a_tok = client.post(
        "/api/v1/auth/guest/onboard",
        json={"access_code": g_code, "destination": "+919860000001", "channel": "sms", "password": "GuestPassword123"},
    ).json()["access_token"]

    # Org A creates a wedding-bound session and optimisation job
    sample_problem = client.get("/api/phase1/scenarios").json()["scenarios"][0]["problem"]
    init_res = client.post(
        "/api/phase2/session/init",
        headers=_h(org_a_tok),
        json={"problem": sample_problem, "wedding_id": w_a},
    )
    assert init_res.status_code == 200
    sess_a = init_res.json()["session_id"]

    job_res = client.post(
        "/api/jobs/optimise",
        headers=_h(org_a_tok),
        json={"session_id": sess_a, "wedding_id": w_a},
    )
    assert job_res.status_code == 200
    job_a = job_res.json()["job"]["job_id"]

    # Cross-tenant session/chatbot/job tampering by Org B is blocked (403)
    assert (
        client.post(
            f"/api/phase2/session/{sess_a}/event",
            headers=_h(org_b_tok),
            json={"event_type": "add_guests", "payload": {"count": 1}},
        ).status_code
        == 403
    )
    assert client.post(f"/api/phase2/session/{sess_a}/reset", headers=_h(org_b_tok), json={}).status_code == 403
    assert (
        client.post(
            "/api/chatbot/command",
            headers=_h(org_b_tok),
            json={"session_id": sess_a, "message": "cancel all"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/jobs/{job_a}", headers=_h(org_b_tok)).status_code == 403
    assert (
        client.post(
            "/api/jobs/optimise",
            headers=_h(org_b_tok),
            json={"session_id": sess_a},
        ).status_code
        == 403
    )

    # WebSocket security checks:
    # 1. Missing token rejected
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/seating/wedding:{w_a}"):
            pass

    # 2. Disallowed Origin rejected even with valid token
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            f"/ws/seating/wedding:{w_a}?token={org_a_tok}",
            headers={"origin": "https://evil.attacker"},
        ):
            pass

    # 3. Cross-tenant wedding & session subscriptions by Org B rejected
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/seating/wedding:{w_a}?token={org_b_tok}"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/seating/session:{sess_a}?token={org_b_tok}"):
            pass

    # 4. Non-admin subscribing to global rejected
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/seating/global?token={org_a_tok}"):
            pass

    # 5. Guest of Wedding A can subscribe to wedding:<w_a> cleanly (with allowed Origin), but NOT session:<sess_a>
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/seating/session:{sess_a}?token={guest_a_tok}"):
            pass

    with client.websocket_connect(
        f"/ws/seating/wedding:{w_a}?token={guest_a_tok}",
        headers={"origin": "http://127.0.0.1:5173"},
    ) as ws:
        hello = ws.receive_json()
        assert hello["type"] == "connected"


def test_production_secrets_demo_account_migration_and_legacy_routes_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Require explicit JWT secrets outside development
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("OTP_PROVIDER", "email")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("SHUNYA_JWT_SECRET", raising=False)

    with pytest.raises(RuntimeError):
        get_settings().validate_startup_safety()
    with pytest.raises(RuntimeError):
        _get_jwt_secret()

    strong_secret = "prod-super-strong-32byte-jwt-secret-key-2026"
    monkeypatch.setenv("JWT_SECRET_KEY", strong_secret)
    monkeypatch.setenv("SHUNYA_JWT_SECRET", strong_secret)
    assert _get_jwt_secret() == strong_secret.encode("utf-8")

    # 2. Legacy /api/platform/* routes and demo-accounts return 404 in production
    client = TestClient(app)
    assert client.get("/api/platform/auth/demo-accounts").status_code == 404
    assert client.post("/api/platform/auth/login", json={"email": "admin@shunya.in", "password": "Admin@123"}).status_code == 404

    # 3. Legacy SQLite init_and_seed_db in production never creates demo users,
    #    and safely disables previously seeded unchanged demo users without deleting genuine data.
    legacy_db = tmp_path / "legacy_prod.db"
    set_db_path(legacy_db)
    try:
        # Simulate an older DB that had seeded demo accounts + 1 rotated password + 1 genuine customer
        monkeypatch.setenv("APP_ENV", "development")
        init_and_seed_db()
        with sqlite3.connect(str(legacy_db)) as conn:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE email = ?",
                (legacy_hash_password("CustomStrong@999"), "org@utsavheritage.in"),
            )
            conn.execute(
                "INSERT INTO users (email, password_hash, full_name, role, organisation_id, active, phone, created_at) VALUES (?, ?, ?, ?, 1, 1, '', '2026-12-19')",
                ("real.customer@jaipur.in", legacy_hash_password("Customer@999"), "Genuine Customer", "organisation"),
            )
            conn.commit()

        # Switch to production and run init_and_seed_db() migration check
        monkeypatch.setenv("APP_ENV", "production")
        init_and_seed_db()

        with sqlite3.connect(str(legacy_db)) as conn:
            conn.row_factory = sqlite3.Row
            admin_row = conn.execute("SELECT active FROM users WHERE email = 'admin@shunya.in'").fetchone()
            unchanged_org = conn.execute("SELECT active FROM users WHERE email = 'org@royalbandhan.in'").fetchone()
            rotated_org = conn.execute("SELECT active FROM users WHERE email = 'org@utsavheritage.in'").fetchone()
            genuine_row = conn.execute("SELECT active FROM users WHERE email = 'real.customer@jaipur.in'").fetchone()
            wedding_count = conn.execute("SELECT COUNT(*) FROM weddings").fetchone()[0]

            assert admin_row["active"] == 0
            assert unchanged_org["active"] == 0
            assert rotated_org["active"] == 1
            assert genuine_row["active"] == 1
            assert wedding_count >= 1  # No genuine/wedding data deleted
    finally:
        set_db_path(ROOT_DIR / "data" / "shunya_platform.db")

    # 4. SaaS DB disables unchanged DEV_TEST_PASSWORD accounts outside development cleanly
    saas_db = tmp_path / "saas_prod.db"
    saas_url = f"sqlite:///{saas_db.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", saas_url)
    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", saas_url)
    cfg.attributes["database_url"] = saas_url
    command.upgrade(cfg, "head")
    eng = build_engine(saas_url)
    _ensure_guest_profile_columns(eng)
    sf = build_session_factory(eng)
    with sf() as db:
        monkeypatch.setenv("APP_ENV", "development")
        seed_dev_test_accounts(db, settings=get_settings())
        # Add genuine org user
        roles = seed_roles_and_permissions(db)
        org = db.scalar(select(Organisation))
        assert org is not None
        genuine = User(
            email="real.saas@jaipur.in",
            full_name="Real Org Owner",
            password_hash=hash_password("GenuinePass123"),
            role_id=roles["organisation"].id,
            is_active=True,
            email_verified=True,
        )
        db.add(genuine)
        db.commit()

        monkeypatch.setenv("APP_ENV", "production")
        disabled_cnt = disable_dev_test_accounts_outside_dev(db, settings=get_settings())
        assert disabled_cnt >= 5
        dev_org = db.scalar(select(User).where(User.email == "org@shunya.test"))
        real_org = db.scalar(select(User).where(User.email == "real.saas@jaipur.in"))
        assert dev_org is not None and dev_org.is_active is False and dev_org.password_hash is None
        assert real_org is not None and real_org.is_active is True
    eng.dispose()
