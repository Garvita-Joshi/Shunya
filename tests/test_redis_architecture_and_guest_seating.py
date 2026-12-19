"""Verify Redis-style caching, optimistic concurrency, idempotency, fault-tolerant jobs/DLQ, WebSockets, and relative seating."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import app  # noqa: E402
from backend.core.bootstrap import _ensure_guest_profile_columns  # noqa: E402
from backend.core.config import ROOT_DIR  # noqa: E402
from backend.core.database import build_engine, build_session_factory, get_db  # noqa: E402
from backend.models import seed_roles_and_permissions  # noqa: E402
from backend.services.otp_provider import InMemoryOTPProvider, set_otp_provider_override  # noqa: E402
from backend.services.redis_runtime import result_cache  # noqa: E402


@pytest.fixture()
def arch_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "arch_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "console")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("OTP_MAX_REQUESTS_PER_HOUR", "100")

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
    otp_spy = InMemoryOTPProvider()
    set_otp_provider_override(otp_spy)
    result_cache.clear()

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    yield client, otp_spy

    app.dependency_overrides.pop(get_db, None)
    set_otp_provider_override(None)
    engine.dispose()


def _h(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def test_distributed_cache_optimistic_concurrency_idempotency_and_ws(arch_env) -> None:
    client, _ = arch_env

    org_tok = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Cache Test Org",
            "org_code": "CTO",
            "owner_name": "Meera",
            "email": "meera@cto.test",
            "password": "OrgPassword123",
        },
    ).json()["access_token"]

    # 1. Distributed Result Cache (cache miss -> cache hit)
    ev = client.post(
        "/api/events/create",
        headers=_h(org_tok),
        json={"event_name": "Cache Test", "guest_count": 12, "table_count": 2, "default_table_capacity": 8, "seed": 77},
    )
    assert ev.status_code == 200
    problem = ev.json()["problem"]

    s1 = client.post("/api/events/solve", headers=_h(org_tok), json={"problem": problem, "strategy": "compare", "time_limit_seconds": 4.0})
    assert s1.status_code == 200
    assert s1.json()["cache"]["hit"] is False

    s2 = client.post("/api/events/solve", headers=_h(org_tok), json={"problem": problem, "strategy": "compare", "time_limit_seconds": 4.0})
    assert s2.status_code == 200
    assert s2.json()["cache"]["hit"] is True
    assert s2.json()["cpsat"]["assignments"] == s1.json()["cpsat"]["assignments"]

    # 2. Optimistic Concurrency Control + Idempotency + WebSocket Real-Time Fan-Out
    init_res = client.post("/api/phase2/session/init", headers=_h(org_tok), json={"problem": problem})
    assert init_res.status_code == 200
    sess_id = init_res.json()["session_id"]
    assert init_res.json()["version"] == 1

    with client.websocket_connect(f"/ws/seating/session:{sess_id}") as ws:
        ws.send_json({"type": "auth", "token": org_tok})
        hello = ws.receive_json()
        assert hello["type"] == "connected"

        # Organiser A applies an addition at expected_version=1 with Idempotency-Key
        r_a = client.post(
            f"/api/phase2/session/{sess_id}/event",
            headers={**_h(org_tok), "Idempotency-Key": "arrival-evt-001"},
            json={"event_type": "add_guests", "payload": {"count": 1}, "expected_version": 1},
        )
        assert r_a.status_code == 200
        assert r_a.json()["committed"] is True
        assert r_a.json()["version"] == 2
        assert r_a.json()["idempotent_replay"] is False

        # WebSocket pushed real-time seating update
        ws_msg = ws.receive_json()
        assert ws_msg["type"] == "seating.updated"
        assert ws_msg["version"] == 2

    # Safe retry with same Idempotency-Key + same payload returns cached replay without re-executing
    r_retry = client.post(
        f"/api/phase2/session/{sess_id}/event",
        headers={**_h(org_tok), "Idempotency-Key": "arrival-evt-001"},
        json={"event_type": "add_guests", "payload": {"count": 1}, "expected_version": 1},
    )
    assert r_retry.status_code == 200
    assert r_retry.headers.get("X-Idempotency-Replayed") == "true"
    assert r_retry.json()["idempotent_replay"] is True
    assert r_retry.json()["version"] == 2

    # Reusing same Idempotency-Key with DIFFERENT payload is rejected (422)
    r_mismatch = client.post(
        f"/api/phase2/session/{sess_id}/event",
        headers={**_h(org_tok), "Idempotency-Key": "arrival-evt-001"},
        json={"event_type": "add_guests", "payload": {"count": 2}, "expected_version": 2},
    )
    assert r_mismatch.status_code == 422

    # Organiser B attempts stale write with expected_version=1 -> 409 Conflict
    r_conflict = client.post(
        f"/api/phase2/session/{sess_id}/event",
        headers={**_h(org_tok), "Idempotency-Key": "org-b-stale-write"},
        json={"event_type": "add_guests", "payload": {"count": 1}, "expected_version": 1},
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["detail"]["code"] == "VERSION_CONFLICT"
    assert r_conflict.json()["detail"]["current_version"] == 2

    # Organiser B refreshes expected_version=2 and retries -> commits cleanly to v3
    r_ok = client.post(
        f"/api/phase2/session/{sess_id}/event",
        headers={**_h(org_tok), "Idempotency-Key": "org-b-retried-write"},
        json={"event_type": "add_guests", "payload": {"count": 1}, "expected_version": 2},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["version"] == 3


def test_fault_tolerant_job_retry_and_dead_letter_queue(arch_env) -> None:
    client, _ = arch_env
    org_tok = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Job Test Org",
            "org_code": "JTO",
            "owner_name": "Karan",
            "email": "karan@jto.test",
            "password": "OrgPassword123",
        },
    ).json()["access_token"]

    ev = client.post(
        "/api/events/create",
        headers=_h(org_tok),
        json={"event_name": "Job Test", "guest_count": 10, "table_count": 2, "default_table_capacity": 6, "seed": 11},
    )
    problem = ev.json()["problem"]

    # Transient 1 failure recovers via exponential backoff retry -> COMPLETED
    j_ok = client.post(
        "/api/jobs/optimise",
        headers=_h(org_tok),
        json={"problem": problem, "strategy": "compare", "max_retries": 3, "simulate_transient_failures": 1},
    )
    assert j_ok.status_code == 200
    jid_ok = j_ok.json()["job"]["job_id"]
    for _ in range(40):
        cur = client.get(f"/api/jobs/{jid_ok}", headers=_h(org_tok)).json()["job"]
        if cur["status"] in {"COMPLETED", "FAILED", "DEAD_LETTER"}:
            break
        time.sleep(0.05)
    assert cur["status"] == "COMPLETED"
    assert cur["attempts"] == 2

    # Exhausting retries moves job into DEAD_LETTER queue
    j_dlq = client.post(
        "/api/jobs/optimise",
        headers=_h(org_tok),
        json={"problem": problem, "strategy": "compare", "max_retries": 2, "simulate_transient_failures": 3},
    )
    jid_dlq = j_dlq.json()["job"]["job_id"]
    for _ in range(40):
        cur_dlq = client.get(f"/api/jobs/{jid_dlq}", headers=_h(org_tok)).json()["job"]
        if cur_dlq["status"] in {"COMPLETED", "DEAD_LETTER"}:
            break
        time.sleep(0.05)
    assert cur_dlq["status"] == "DEAD_LETTER"

    rt = client.get("/api/runtime/status", headers=_h(org_tok)).json()
    assert rt["cache"]["hits"] >= 0
    assert rt["jobs"]["dead_letter_count"] >= 1


def test_relative_pre_event_and_live_seating_participation(arch_env) -> None:
    client, otp_spy = arch_env

    org_tok = client.post(
        "/api/v1/auth/organisation/register",
        json={
            "name": "Heritage Seating",
            "org_code": "HSE",
            "owner_name": "Meera",
            "email": "meera@hse.test",
            "password": "OrgPassword123",
            "city": "Jaipur",
        },
    ).json()["access_token"]

    w_id = client.post(
        "/api/v1/org/weddings",
        headers=_h(org_tok),
        json={"title": "Riya & Dev Banquet", "couple_names": "Riya & Dev", "start_date": "2026-12-20", "end_date": "2026-12-22"},
    ).json()["wedding"]["id"]

    # Invite bride & onboard, add relative + unrelated guest, solve seating
    b_code = client.post(
        f"/api/v1/org/weddings/{w_id}/invitations",
        headers=_h(org_tok),
        json={"invite_type": "bride", "intended_name": "Riya", "intended_phone": "+919840000001"},
    ).json()["access_code"]
    bride_tok = client.post(
        "/api/v1/auth/couple/onboard",
        json={"access_code": b_code, "destination": "+919840000001", "channel": "sms", "password": "BridePassword123"},
    ).json()["access_token"]

    gp_self = client.post(
        f"/api/v1/couple/weddings/{w_id}/guests",
        headers=_h(bride_tok),
        json={"solver_guest_id": 101, "full_name": "Kaka Ji", "phone": "+919840000010", "family_id": "FAM-KAKA"},
    ).json()["guest"]["id"]
    client.post(
        f"/api/v1/couple/weddings/{w_id}/guests",
        headers=_h(bride_tok),
        json={"solver_guest_id": 102, "full_name": "Secret Outsider", "phone": "+919840000099", "family_id": "FAM-OUT"},
    )
    rel_code = client.post(
        f"/api/v1/couple/weddings/{w_id}/invitations/guest",
        headers=_h(bride_tok),
        json={"intended_name": "Kaka Ji", "intended_phone": "+919840000010", "guest_profile_id": gp_self},
    ).json()["access_code"]
    rel_tok = client.post(
        "/api/v1/auth/guest/onboard",
        json={"access_code": rel_code, "destination": "+919840000010", "channel": "sms", "password": "GuestPassword123"},
    ).json()["access_token"]

    # Solve seating via WebSocket + OCC
    with client.websocket_connect(f"/ws/seating/wedding:{w_id}") as ws:
        ws.send_json({"type": "auth", "token": rel_tok})
        assert ws.receive_json()["type"] == "connected"
        solve_res = client.post(
            f"/api/v1/org/weddings/{w_id}/seating/solve",
            headers={**_h(org_tok), "Idempotency-Key": "solve-w-1"},
            json={"solver": "cpsat", "expected_version": 1},
        )
        assert solve_res.status_code == 200
        assert solve_res.json()["version"] == 2
        push = ws.receive_json()
        assert push["type"] == "seating.updated"
        assert push["version"] == 2

    # Stale expected_version on wedding solve returns 409
    stale_solve = client.post(
        f"/api/v1/org/weddings/{w_id}/seating/solve",
        headers={**_h(org_tok), "Idempotency-Key": "solve-w-stale"},
        json={"solver": "cpsat", "expected_version": 1},
    )
    assert stale_solve.status_code == 409

    # Relative views Pre-Event & Live Seating tables + submits pre-event preference cleanly (no PII leaked)
    pref_res = client.post(
        f"/api/v1/guest/weddings/{w_id}/seating-preference",
        headers=_h(rel_tok),
        json={"guest_name": "Kaka Ji", "family_grouping_note": "Near heater & stage", "elderly_comfort": True},
    )
    assert pref_res.status_code == 201

    exp = client.get(f"/api/v1/guest/weddings/{w_id}/experience", headers=_h(rel_tok))
    assert exp.status_code == 200
    body = exp.json()
    assert body["seating"]["version"] == 2
    assert len(body["seating"]["tables"]) >= 2
    assert any(t["contains_self"] for t in body["seating"]["tables"])
    assert "Secret Outsider" not in str(body)
    assert len(body["seating_preferences"]) == 1
