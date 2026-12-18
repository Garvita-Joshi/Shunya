"""Phase C2.3 Invitation & Onboarding Tests: Bride/Groom single-use invites, Guest multi-wedding linking."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.core.config import ROOT_DIR
from backend.core.database import build_engine, build_session_factory, get_db
from backend.models import GuestProfile, Invitation, Organisation, User, Wedding, WeddingMembership
from backend.routers.auth_v1 import router as auth_v1_router
from backend.services.auth_service import register_organisation, utc_now
from backend.services.invitation_service import (
    create_invitation,
    regenerate_invitation,
    revoke_invitation,
)
from backend.services.otp_provider import InMemoryOTPProvider, set_otp_provider_override


@pytest.fixture()
def c2_3_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "c2_3_invites.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OTP_PROVIDER", "console")
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("OTP_MAX_REQUESTS_PER_HOUR", "20")

    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    session_factory = build_session_factory(engine)
    otp_spy = InMemoryOTPProvider()
    set_otp_provider_override(otp_spy)

    test_app = FastAPI()
    test_app.include_router(auth_v1_router)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    test_app.dependency_overrides[get_db] = _override_db
    client = TestClient(test_app)

    # Seed an approved organisation and two weddings
    with session_factory() as db:
        org, owner = register_organisation(
            db,
            name="Royal Bandhan",
            org_code="RBE",
            owner_name="Meera Rathore",
            email="meera@rbe.test",
            password="OrgPassword123",
        )
        org.approval_status = "APPROVED"
        w1 = Wedding(
            organisation_id=org.id,
            title="Ananya & Vikram Royal Wedding",
            couple_names="Ananya & Vikram",
            city="Jaipur",
            start_date="2026-11-20",
            end_date="2026-11-22",
            created_by_user_id=owner.id,
        )
        w2 = Wedding(
            organisation_id=org.id,
            title="Diya & Kabir Udaipur Celebration",
            couple_names="Diya & Kabir",
            city="Udaipur",
            start_date="2026-12-10",
            end_date="2026-12-12",
            created_by_user_id=owner.id,
        )
        db.add_all([w1, w2])
        db.commit()
        ids = {"org_id": org.id, "owner_id": owner.id, "w1_id": w1.id, "w2_id": w2.id}

    yield client, session_factory, otp_spy, ids

    set_otp_provider_override(None)
    engine.dispose()


def test_bride_and_groom_separate_onboarding_single_use_and_revocation(c2_3_env) -> None:
    client, session_factory, otp_spy, ids = c2_3_env

    with session_factory() as db:
        owner = db.get(User, ids["owner_id"])
        assert owner is not None
        bride_inv, bride_code = create_invitation(
            db,
            wedding_id=ids["w1_id"],
            invite_type="bride",
            intended_name="Ananya Verma",
            intended_phone="+919800001111",
            actor_user=owner,
        )
        groom_inv, groom_code = create_invitation(
            db,
            wedding_id=ids["w1_id"],
            invite_type="groom",
            intended_name="Vikram Singh",
            intended_email="vikram@couple.test",
            actor_user=owner,
        )
        # Raw access code is NOT stored in plaintext in DB
        assert bride_inv.code_hash != bride_code
        assert bride_code not in bride_inv.code_hash

    # Validate bride invite preview
    val = client.post("/api/v1/auth/invitations/validate", json={"access_code": bride_code})
    assert val.status_code == 200
    assert val.json()["invite_type"] == "bride"
    assert val.json()["intended_name"] == "Ananya Verma"

    # Wrong destination cannot request OTP for bride's invitation
    wrong_dest = client.post(
        "/api/v1/auth/otp/request",
        json={
            "destination": "+919999999999",
            "channel": "sms",
            "purpose": "bride_onboard",
            "access_code": bride_code,
        },
    )
    assert wrong_dest.status_code == 403

    # Bride requests OTP and completes onboarding
    assert (
        client.post(
            "/api/v1/auth/otp/request",
            json={
                "destination": "+919800001111",
                "channel": "sms",
                "purpose": "bride_onboard",
                "access_code": bride_code,
            },
        ).status_code
        == 200
    )
    bride_otp = otp_spy.sent[-1].code
    bride_res = client.post(
        "/api/v1/auth/couple/onboard",
        json={
            "access_code": bride_code,
            "destination": "+919800001111",
            "channel": "sms",
            "otp_code": bride_otp,
        },
    )
    assert bride_res.status_code == 200
    bride_body = bride_res.json()
    assert bride_body["member_role"] == "bride"
    assert bride_body["wedding_id"] == ids["w1_id"]
    assert bride_body["user"]["role"] == "bride"

    # Bride invitation is single-use: validating or reusing fails
    assert client.post("/api/v1/auth/invitations/validate", json={"access_code": bride_code}).status_code == 400

    # Regenerate groom invitation -> old groom_code revoked, new code works
    with session_factory() as db:
        owner = db.get(User, ids["owner_id"])
        assert owner is not None
        _, new_groom_code = regenerate_invitation(
            db, invitation_id=groom_inv.id, actor_user=owner
        )

    assert client.post("/api/v1/auth/invitations/validate", json={"access_code": groom_code}).status_code == 400
    assert (
        client.post(
            "/api/v1/auth/otp/request",
            json={
                "destination": "vikram@couple.test",
                "channel": "email",
                "purpose": "groom_onboard",
                "access_code": new_groom_code,
            },
        ).status_code
        == 200
    )
    groom_otp = otp_spy.sent[-1].code
    groom_res = client.post(
        "/api/v1/auth/couple/onboard",
        json={
            "access_code": new_groom_code,
            "destination": "vikram@couple.test",
            "channel": "email",
            "otp_code": groom_otp,
        },
    )
    assert groom_res.status_code == 200
    groom_body = groom_res.json()
    assert groom_body["member_role"] == "groom"
    assert groom_body["user"]["id"] != bride_body["user"]["id"]
    assert groom_body["wedding_id"] == bride_body["wedding_id"] == ids["w1_id"]


def test_guest_multi_wedding_onboarding_expiry_and_revocation(c2_3_env) -> None:
    client, session_factory, otp_spy, ids = c2_3_env

    with session_factory() as db:
        owner = db.get(User, ids["owner_id"])
        assert owner is not None
        gp1 = GuestProfile(
            wedding_id=ids["w1_id"], solver_guest_id=12, full_name="Rajesh Uncle", phone="+919811112222"
        )
        gp2 = GuestProfile(
            wedding_id=ids["w2_id"], solver_guest_id=45, full_name="Rajesh Uncle", phone="+919811112222"
        )
        db.add_all([gp1, gp2])
        db.flush()

        inv_w1, code_w1 = create_invitation(
            db,
            wedding_id=ids["w1_id"],
            invite_type="guest",
            intended_name="Rajesh Uncle",
            intended_phone="+919811112222",
            guest_profile_id=gp1.id,
            actor_user=owner,
        )
        inv_w2, code_w2 = create_invitation(
            db,
            wedding_id=ids["w2_id"],
            invite_type="guest",
            intended_name="Rajesh Uncle",
            intended_phone="+919811112222",
            guest_profile_id=gp2.id,
            actor_user=owner,
        )
        inv_exp, code_exp = create_invitation(
            db,
            wedding_id=ids["w2_id"],
            invite_type="guest",
            intended_name="Expired Guest",
            intended_phone="+919811113333",
            actor_user=owner,
        )
        inv_exp.expires_at = utc_now() - timedelta(hours=1)
        inv_rev, code_rev = create_invitation(
            db,
            wedding_id=ids["w2_id"],
            invite_type="guest",
            intended_name="Revoked Guest",
            intended_phone="+919811114444",
            actor_user=owner,
        )
        db.commit()
        revoke_invitation(db, invitation_id=inv_rev.id, actor_user=owner)

    # Expired & revoked invitations are rejected
    assert client.post("/api/v1/auth/invitations/validate", json={"access_code": code_exp}).status_code == 400
    assert client.post("/api/v1/auth/invitations/validate", json={"access_code": code_rev}).status_code == 400

    # Guest onboards into Wedding 1
    assert (
        client.post(
            "/api/v1/auth/otp/request",
            json={
                "destination": "+919811112222",
                "channel": "sms",
                "purpose": "guest_onboard",
                "access_code": code_w1,
            },
        ).status_code
        == 200
    )
    otp1 = otp_spy.sent[-1].code
    res1 = client.post(
        "/api/v1/auth/guest/onboard",
        json={
            "access_code": code_w1,
            "destination": "+919811112222",
            "channel": "sms",
            "otp_code": otp1,
        },
    )
    assert res1.status_code == 200
    guest_user_id = res1.json()["user"]["id"]
    assert res1.json()["solver_guest_id"] == 12

    # Same guest onboards into Wedding 2 -> links to EXISTING guest account!
    assert (
        client.post(
            "/api/v1/auth/otp/request",
            json={
                "destination": "+919811112222",
                "channel": "sms",
                "purpose": "guest_onboard",
                "access_code": code_w2,
            },
        ).status_code
        == 200
    )
    otp2 = otp_spy.sent[-1].code
    res2 = client.post(
        "/api/v1/auth/guest/onboard",
        json={
            "access_code": code_w2,
            "destination": "+919811112222",
            "channel": "sms",
            "otp_code": otp2,
        },
    )
    assert res2.status_code == 200
    assert res2.json()["user"]["id"] == guest_user_id
    memberships = res2.json()["user"]["wedding_memberships"]
    assert {m["wedding_id"] for m in memberships} == {ids["w1_id"], ids["w2_id"]}

    # Verify DB has exactly one guest user and two memberships
    with session_factory() as db:
        rows = db.scalars(select(WeddingMembership).where(WeddingMembership.user_id == guest_user_id)).all()
        assert len(rows) == 2
