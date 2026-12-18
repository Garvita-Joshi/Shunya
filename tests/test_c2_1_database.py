"""Phase C2.1 Database Foundation Tests: SQLAlchemy 2.x models, constraints, Alembic migrations."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.core.config import ROOT_DIR, Settings
from backend.core.database import build_engine, build_session_factory
from backend.models import (
    AuditLog,
    AuthSession,
    CANONICAL_PERMISSIONS,
    CANONICAL_ROLES,
    EmployeeAssignment,
    EmployeeProfile,
    GuestProfile,
    Invitation,
    OTPVerification,
    Organisation,
    OrganisationMembership,
    PasswordResetToken,
    Permission,
    Role,
    RolePermission,
    User,
    Wedding,
    WeddingFunction,
    WeddingMembership,
    allocate_next_employee_code,
    normalize_org_code,
    seed_roles_and_permissions,
)

EXPECTED_TABLES = {
    "roles",
    "permissions",
    "role_permissions",
    "users",
    "organisations",
    "organisation_memberships",
    "employee_profiles",
    "weddings",
    "wedding_functions",
    "guest_profiles",
    "invitations",
    "wedding_memberships",
    "employee_assignments",
    "otp_verifications",
    "password_reset_tokens",
    "auth_sessions",
    "audit_logs",
}


def _make_alembic_config(db_url: str) -> AlembicConfig:
    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["database_url"] = db_url
    return cfg


@pytest.fixture()
def migrated_db(tmp_path: Path):
    """Create a fresh SQLite database upgraded via Alembic and yield (session_factory, engine, db_url)."""
    db_file = tmp_path / "test_shunya_c2_1.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = _make_alembic_config(db_url)
    command.upgrade(cfg, "head")

    engine = build_engine(db_url)
    session_factory = build_session_factory(engine)
    yield session_factory, engine, db_url
    engine.dispose()


def test_alembic_upgrade_downgrade_roundtrip_and_schema_parity(tmp_path: Path) -> None:
    db_file = tmp_path / "roundtrip.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = _make_alembic_config(db_url)

    # Upgrade to head
    command.upgrade(cfg, "head")
    engine = build_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)
    assert "alembic_version" in tables
    engine.dispose()

    # Verify zero schema drift between ORM models and Alembic migration
    command.check(cfg)

    # Downgrade to base drops all 17 application tables cleanly
    command.downgrade(cfg, "base")
    engine = build_engine(db_url)
    remaining = set(inspect(engine).get_table_names())
    assert EXPECTED_TABLES.isdisjoint(remaining)
    engine.dispose()

    # Re-upgrade cleanly
    command.upgrade(cfg, "head")
    engine = build_engine(db_url)
    assert EXPECTED_TABLES.issubset(set(inspect(engine).get_table_names()))
    engine.dispose()


def test_seed_roles_and_permissions_is_idempotent(migrated_db) -> None:
    session_factory, _, _ = migrated_db
    with session_factory() as db:
        first = seed_roles_and_permissions(db)
        db.commit()
        second = seed_roles_and_permissions(db)
        db.commit()

        assert set(first.keys()) == {code for code, _, _ in CANONICAL_ROLES}
        assert set(second.keys()) == set(first.keys())

        role_count = len(db.scalars(select(Role)).all())
        perm_count = len(db.scalars(select(Permission)).all())
        rp_count = len(db.scalars(select(RolePermission)).all())

        assert role_count == len(CANONICAL_ROLES)
        assert perm_count == len(CANONICAL_PERMISSIONS)
        assert rp_count > 0


def test_user_requires_email_or_phone_and_enforces_uniqueness(migrated_db) -> None:
    session_factory, _, _ = migrated_db
    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        db.commit()

        # Both email and phone NULL violates CHECK constraint
        bad_user = User(full_name="No Contact", role_id=roles["guest"].id)
        db.add(bad_user)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        u1 = User(email="admin@shunya.test", full_name="Admin One", role_id=roles["admin"].id)
        db.add(u1)
        db.commit()

        # Duplicate email violates UNIQUE
        u2 = User(email="admin@shunya.test", full_name="Admin Two", role_id=roles["admin"].id)
        db.add(u2)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_organisation_defaults_unique_org_code_and_check_constraints(migrated_db) -> None:
    session_factory, _, _ = migrated_db
    assert normalize_org_code("  rbe ") == "RBE"
    with pytest.raises(ValueError):
        normalize_org_code("a")
    with pytest.raises(ValueError):
        normalize_org_code("BAD-CODE")

    with session_factory() as db:
        org = Organisation(
            name="Royal Bandhan Events",
            org_code=normalize_org_code("rbe"),
            contact_email="rbe@shunya.test",
        )
        db.add(org)
        db.commit()
        db.refresh(org)

        assert org.approval_status == "PENDING_APPROVAL"
        assert org.employee_seq == 0

        # Duplicate org_code rejected
        dup_org = Organisation(
            name="Duplicate Code Co",
            org_code="RBE",
            contact_email="other@shunya.test",
        )
        db.add(dup_org)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Invalid approval_status rejected
        bad_status = Organisation(
            name="Invalid Status Org",
            org_code="INV",
            contact_email="inv@shunya.test",
            approval_status="AUTO_APPROVED",
        )
        db.add(bad_status)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_employee_id_global_uniqueness_monotonic_non_reuse_and_single_org_rule(migrated_db) -> None:
    session_factory, _, _ = migrated_db
    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        org_abc = Organisation(
            name="Alpha Weddings",
            org_code="ABC",
            contact_email="alpha@shunya.test",
            approval_status="APPROVED",
        )
        org_xyz = Organisation(
            name="Xenon Celebrations",
            org_code="XYZ",
            contact_email="xenon@shunya.test",
            approval_status="APPROVED",
        )
        db.add_all([org_abc, org_xyz])
        db.flush()

        # Allocate ABC-0001, ABC-0002, XYZ-0001
        code_a1 = allocate_next_employee_code(db, org_abc.id)
        code_a2 = allocate_next_employee_code(db, org_abc.id)
        code_x1 = allocate_next_employee_code(db, org_xyz.id)
        assert code_a1 == "ABC-0001"
        assert code_a2 == "ABC-0002"
        assert code_x1 == "XYZ-0001"

        emp1 = User(email="emp1@alpha.test", full_name="Aarav Sharma", role_id=roles["employee"].id)
        emp2 = User(email="emp2@alpha.test", full_name="Meera Nair", role_id=roles["employee"].id)
        db.add_all([emp1, emp2])
        db.flush()

        db.add(OrganisationMembership(organisation_id=org_abc.id, user_id=emp1.id, org_role="employee"))
        ep1 = EmployeeProfile(user_id=emp1.id, organisation_id=org_abc.id, employee_code=code_a1)
        db.add(ep1)
        db.commit()

        # Deactivating emp1 must NOT allow ABC-0001 to be reused
        ep1.is_active = False
        ep1.deactivated_at = datetime.now(timezone.utc)
        db.commit()

        code_a3 = allocate_next_employee_code(db, org_abc.id)
        assert code_a3 == "ABC-0003"

        # DB-level UNIQUE prevents manually inserting duplicate employee_code
        db.add(EmployeeProfile(user_id=emp2.id, organisation_id=org_abc.id, employee_code="ABC-0001"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Employee belongs to strictly ONE organisation (UNIQUE(user_id) on organisation_memberships)
        db.add(OrganisationMembership(organisation_id=org_xyz.id, user_id=emp1.id, org_role="employee"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_employee_multiple_weddings_and_separate_bride_groom_accounts(migrated_db) -> None:
    session_factory, _, _ = migrated_db
    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        org = Organisation(
            name="Royal Bandhan",
            org_code="RBE",
            contact_email="royal@shunya.test",
            approval_status="APPROVED",
        )
        db.add(org)
        db.flush()

        w1 = Wedding(
            organisation_id=org.id,
            title="Ananya & Vikram",
            couple_names="Ananya & Vikram",
            start_date="2026-11-20",
            end_date="2026-11-22",
        )
        w2 = Wedding(
            organisation_id=org.id,
            title="Diya & Kabir",
            couple_names="Diya & Kabir",
            start_date="2026-12-05",
            end_date="2026-12-07",
        )
        db.add_all([w1, w2])
        db.flush()

        fn1 = WeddingFunction(
            wedding_id=w1.id,
            name="Sangeet Gala",
            event_date="2026-11-20",
            venue="Rambagh Courtyard",
        )
        db.add(fn1)
        db.flush()

        emp = User(email="coord@rbe.test", full_name="Rohan Kapoor", role_id=roles["employee"].id)
        bride = User(phone="+919800000001", full_name="Ananya Verma", role_id=roles["bride"].id)
        groom = User(phone="+919800000002", full_name="Vikram Singh", role_id=roles["groom"].id)
        extra_bride = User(phone="+919800000003", full_name="Duplicate Bride", role_id=roles["bride"].id)
        db.add_all([emp, bride, groom, extra_bride])
        db.flush()

        # Employee assigned to two weddings in same org (head on w1, member on w2)
        db.add_all([
            EmployeeAssignment(
                organisation_id=org.id,
                wedding_id=w1.id,
                function_id=fn1.id,
                employee_user_id=emp.id,
                assignment_role="head",
                responsibility="Lead seating & VIP hospitality",
            ),
            EmployeeAssignment(
                organisation_id=org.id,
                wedding_id=w2.id,
                employee_user_id=emp.id,
                assignment_role="member",
                responsibility="Guest desk support",
            ),
        ])

        # Separate bride and groom accounts on same wedding succeed
        db.add_all([
            WeddingMembership(wedding_id=w1.id, user_id=bride.id, member_role="bride"),
            WeddingMembership(wedding_id=w1.id, user_id=groom.id, member_role="groom"),
        ])
        db.commit()

        assignments = db.scalars(
            select(EmployeeAssignment).where(EmployeeAssignment.employee_user_id == emp.id)
        ).all()
        assert len(assignments) == 2
        assert {a.assignment_role for a in assignments} == {"head", "member"}

        # Second active bride on the same wedding is blocked by partial unique index
        db.add(WeddingMembership(wedding_id=w1.id, user_id=extra_bride.id, member_role="bride"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_single_guest_belongs_to_multiple_weddings_without_duplicate_in_same_wedding(migrated_db) -> None:
    session_factory, _, _ = migrated_db
    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        org = Organisation(
            name="Jaipur Events",
            org_code="JPR",
            contact_email="jpr@shunya.test",
            approval_status="APPROVED",
        )
        db.add(org)
        db.flush()

        w1 = Wedding(
            organisation_id=org.id,
            title="Wedding One",
            couple_names="A & B",
            start_date="2026-11-10",
            end_date="2026-11-12",
        )
        w2 = Wedding(
            organisation_id=org.id,
            title="Wedding Two",
            couple_names="C & D",
            start_date="2026-12-10",
            end_date="2026-12-12",
        )
        guest_user = User(phone="+919911223344", full_name="Rajesh Uncle", role_id=roles["guest"].id)
        db.add_all([w1, w2, guest_user])
        db.flush()

        # Link same guest user to both weddings
        db.add_all([
            GuestProfile(wedding_id=w1.id, solver_guest_id=101, full_name="Rajesh Uncle", linked_user_id=guest_user.id),
            GuestProfile(wedding_id=w2.id, solver_guest_id=205, full_name="Rajesh Uncle", linked_user_id=guest_user.id),
            WeddingMembership(wedding_id=w1.id, user_id=guest_user.id, member_role="guest", solver_guest_id=101),
            WeddingMembership(wedding_id=w2.id, user_id=guest_user.id, member_role="guest", solver_guest_id=205),
        ])
        db.commit()

        memberships = db.scalars(
            select(WeddingMembership).where(WeddingMembership.user_id == guest_user.id)
        ).all()
        assert len(memberships) == 2
        assert {m.wedding_id for m in memberships} == {w1.id, w2.id}

        # Duplicate membership for same user in w1 rejected
        db.add(WeddingMembership(wedding_id=w1.id, user_id=guest_user.id, member_role="guest"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_auth_token_models_invitations_otp_reset_sessions_and_audit(migrated_db) -> None:
    session_factory, _, _ = migrated_db
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        roles = seed_roles_and_permissions(db)
        org = Organisation(
            name="Surya Weddings",
            org_code="SRY",
            contact_email="surya@shunya.test",
            approval_status="APPROVED",
        )
        db.add(org)
        db.flush()

        user = User(email="owner@surya.test", full_name="Owner", role_id=roles["organisation"].id)
        wedding = Wedding(
            organisation_id=org.id,
            title="Surya Royal",
            couple_names="Riya & Arjun",
            start_date="2026-11-15",
            end_date="2026-11-17",
        )
        db.add_all([user, wedding])
        db.flush()

        inv = Invitation(
            organisation_id=org.id,
            wedding_id=wedding.id,
            invite_type="bride",
            intended_name="Riya",
            intended_phone="+919876543210",
            code_hash="sha256_unique_invite_hash_1",
            code_prefix="SRY-BR",
            expires_at=now + timedelta(hours=72),
            created_by_user_id=user.id,
        )
        db.add(inv)
        db.flush()

        otp = OTPVerification(
            purpose="bride_onboard",
            channel="sms",
            destination="+919876543210",
            otp_hash="sha256_otp_hash_1",
            invitation_id=inv.id,
            expires_at=now + timedelta(minutes=5),
        )
        reset = PasswordResetToken(
            user_id=user.id,
            token_hash="sha256_reset_hash_1",
            initiated_by_user_id=user.id,
            expires_at=now + timedelta(minutes=30),
        )
        session = AuthSession(
            user_id=user.id,
            token_family_id="fam-001",
            refresh_token_hash="sha256_refresh_hash_1",
            expires_at=now + timedelta(days=7),
        )
        audit = AuditLog(
            actor_user_id=user.id,
            actor_role="organisation",
            organisation_id=org.id,
            wedding_id=wedding.id,
            event_type="invitation.created",
            target_type="invitation",
            target_id=str(inv.id),
        )
        db.add_all([otp, reset, session, audit])
        db.commit()

        assert inv.status == "pending"
        assert otp.attempts == 0
        assert session.revoked_at is None
        assert audit.id is not None

        # Duplicate invitation code_hash rejected
        dup_inv = Invitation(
            organisation_id=org.id,
            wedding_id=wedding.id,
            invite_type="groom",
            intended_name="Arjun",
            intended_phone="+919876543211",
            code_hash="sha256_unique_invite_hash_1",
            expires_at=now + timedelta(hours=72),
        )
        db.add(dup_inv)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_existing_wedding_seating_dataset_preserves_full_payload(migrated_db) -> None:
    """Verify existing 50-guest Shunya seating dataset round-trips cleanly in Wedding.problem_json."""
    dataset_path = ROOT_DIR / "data" / "wedding_50_full.json"
    assert dataset_path.exists()
    raw_problem = dataset_path.read_text(encoding="utf-8")
    parsed_original = json.loads(raw_problem)

    session_factory, _, _ = migrated_db
    with session_factory() as db:
        org = Organisation(
            name="Heritage Jaipur",
            org_code="HTJ",
            contact_email="htj@shunya.test",
            approval_status="APPROVED",
        )
        db.add(org)
        db.flush()

        wedding = Wedding(
            organisation_id=org.id,
            title="Sharma-Mehta 50-Guest Wedding",
            couple_names="Ananya & Vikram",
            start_date="2026-11-24",
            end_date="2026-11-26",
            problem_json=raw_problem,
        )
        db.add(wedding)
        db.commit()

        loaded = db.get(Wedding, wedding.id)
        assert loaded is not None
        parsed_loaded = json.loads(loaded.problem_json)
        assert len(parsed_loaded["guests"]) == len(parsed_original["guests"]) == 50
        assert len(parsed_loaded["tables"]) == len(parsed_original["tables"])


def test_startup_safety_blocks_console_otp_outside_development() -> None:
    dev_settings = Settings(
        app_env="development",
        database_url="sqlite:///data/shunya_saas.db",
        otp_provider="console",
        otp_expiry_minutes=5,
        otp_max_attempts=5,
        access_token_minutes=15,
        refresh_token_days=7,
        invitation_expiry_hours=72,
        password_reset_minutes=30,
    )
    dev_settings.validate_startup_safety()  # Must not raise

    prod_unsafe = Settings(
        app_env="production",
        database_url="postgresql://example/shunya",
        otp_provider="console",
        otp_expiry_minutes=5,
        otp_max_attempts=5,
        access_token_minutes=15,
        refresh_token_days=7,
        invitation_expiry_hours=72,
        password_reset_minutes=30,
    )
    with pytest.raises(RuntimeError, match="console OTP delivery is strictly forbidden"):
        prod_unsafe.validate_startup_safety()

    prod_safe = Settings(
        app_env="production",
        database_url="postgresql://example/shunya",
        otp_provider="email",
        otp_expiry_minutes=5,
        otp_max_attempts=5,
        access_token_minutes=15,
        refresh_token_days=7,
        invitation_expiry_hours=72,
        password_reset_minutes=30,
        jwt_secret_key="prod-secret-key-with-more-than-thirty-two-chars",
    )
    prod_safe.validate_startup_safety()  # Must not raise
