"""Development-only test account seeder for local testing (strictly disabled outside development)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.core.security import hash_password, hash_secret_value
from backend.models import (
    EmployeeAssignment,
    EmployeeProfile,
    GuestProfile,
    Invitation,
    Organisation,
    OrganisationMembership,
    User,
    Wedding,
    WeddingFunction,
    WeddingMembership,
    allocate_next_employee_code,
    seed_roles_and_permissions,
)
from backend.services.auth_service import utc_now

DEV_TEST_PASSWORD = "12345"

DEV_TEST_ACCOUNTS = {
    "admin": {"email": "admin@shunya.test", "password": DEV_TEST_PASSWORD},
    "organisation": {"email": "org@shunya.test", "org_code": "RBE", "password": DEV_TEST_PASSWORD},
    "employee": {"employee_code": "RBE-0001", "email": "employee@shunya.test", "password": DEV_TEST_PASSWORD},
    "bride": {
        "phone": "+919800001111",
        "email": "bride@shunya.test",
        "invite_code": "RBEBR-TEST-0001",
    },
    "groom": {
        "phone": "+919800002222",
        "email": "groom@shunya.test",
        "invite_code": "RBEGR-TEST-0001",
    },
    "guest": {
        "phone": "+919800003333",
        "email": "guest@shunya.test",
        "invite_code": "RBEGU-TEST-0001",
    },
}


def seed_dev_test_accounts(db: Session, settings: Settings | None = None) -> None:
    """Idempotently seed local test accounts for all 5 roles strictly when APP_ENV=development."""
    cfg = settings or get_settings()
    if cfg.app_env != "development":
        return

    roles = seed_roles_and_permissions(db)
    pw_hash = hash_password(DEV_TEST_PASSWORD)

    # 1. Test Admin
    admin = db.scalar(select(User).where(User.email == "admin@shunya.test"))
    if admin is None:
        admin = User(
            email="admin@shunya.test",
            full_name="Shunya Test Admin",
            password_hash=pw_hash,
            role_id=roles["admin"].id,
            is_active=True,
            email_verified=True,
        )
        db.add(admin)
        db.flush()

    # 2. Test Approved Organisation (RBE)
    org = db.scalar(select(Organisation).where(Organisation.org_code == "RBE"))
    if org is None:
        org = Organisation(
            name="Royal Bandhan Events",
            org_code="RBE",
            city="Jaipur",
            contact_email="org@shunya.test",
            contact_phone="+919800000000",
            approval_status="APPROVED",
            approved_by_user_id=admin.id,
            approved_at=utc_now(),
        )
        db.add(org)
        db.flush()

    org_owner = db.scalar(select(User).where(User.email == "org@shunya.test"))
    if org_owner is None:
        org_owner = User(
            email="org@shunya.test",
            phone="+919800000000",
            full_name="Meera Rathore (Org Owner)",
            password_hash=pw_hash,
            role_id=roles["organisation"].id,
            is_active=True,
            email_verified=True,
        )
        db.add(org_owner)
        db.flush()
        db.add(
            OrganisationMembership(
                organisation_id=org.id,
                user_id=org_owner.id,
                org_role="owner",
                is_active=True,
            )
        )
        db.flush()

    # 3. Test Employee (RBE-0001)
    emp_profile = db.scalar(select(EmployeeProfile).where(EmployeeProfile.employee_code == "RBE-0001"))
    if emp_profile is None:
        emp_code = allocate_next_employee_code(db, org.id)
        emp_user = User(
            email="employee@shunya.test",
            phone="+919800000101",
            full_name="Aarav Sharma (Lead Coordinator)",
            password_hash=pw_hash,
            role_id=roles["employee"].id,
            is_active=True,
            email_verified=True,
        )
        db.add(emp_user)
        db.flush()
        db.add(
            OrganisationMembership(
                organisation_id=org.id,
                user_id=emp_user.id,
                org_role="employee",
                is_active=True,
            )
        )
        emp_profile = EmployeeProfile(
            user_id=emp_user.id,
            organisation_id=org.id,
            employee_code=emp_code,
            designation="Lead Wedding Coordinator",
            must_change_password=False,
            is_active=True,
            created_by_user_id=org_owner.id,
        )
        db.add(emp_profile)
        db.flush()
    else:
        emp_user = db.get(User, emp_profile.user_id)

    # 4. Seed two weddings under RBE
    w1 = db.scalar(
        select(Wedding).where(
            Wedding.organisation_id == org.id,
            Wedding.title == "Ananya & Vikram Royal Wedding",
        )
    )
    if w1 is None:
        w1 = Wedding(
            organisation_id=org.id,
            title="Ananya & Vikram Royal Wedding",
            couple_names="Ananya & Vikram",
            city="Jaipur",
            venue="Rambagh Palace Lawns",
            start_date="2026-11-20",
            end_date="2026-11-22",
            status="ongoing",
            progress_pct=78,
            created_by_user_id=org_owner.id,
        )
        db.add(w1)
        db.flush()
        db.add_all(
            [
                WeddingFunction(
                    wedding_id=w1.id,
                    name="Sangeet Gala",
                    event_date="2026-11-20",
                    start_time="19:30",
                    end_time="23:30",
                    venue="Surya Mahal Courtyard",
                ),
                WeddingFunction(
                    wedding_id=w1.id,
                    name="Royal Pheras & Reception",
                    event_date="2026-11-22",
                    start_time="18:00",
                    end_time="23:00",
                    venue="Rambagh Palace Lawns",
                ),
            ]
        )
        if emp_user is not None:
            db.add(
                EmployeeAssignment(
                    organisation_id=org.id,
                    wedding_id=w1.id,
                    employee_user_id=emp_user.id,
                    assignment_role="head",
                    responsibility="Lead seating arrangement & VIP hospitality",
                    assigned_by_user_id=org_owner.id,
                )
            )
        db.flush()

    w2 = db.scalar(
        select(Wedding).where(
            Wedding.organisation_id == org.id,
            Wedding.title == "Diya & Kabir Udaipur Celebration",
        )
    )
    if w2 is None:
        w2 = Wedding(
            organisation_id=org.id,
            title="Diya & Kabir Udaipur Celebration",
            couple_names="Diya & Kabir",
            city="Udaipur",
            venue="Taj Lake Palace Terrace",
            start_date="2026-12-10",
            end_date="2026-12-12",
            status="upcoming",
            progress_pct=45,
            created_by_user_id=org_owner.id,
        )
        db.add(w2)
        db.flush()

    # 5. Pre-onboarded Bride, Groom, and Guest for Returning OTP Login on W1
    bride = db.scalar(select(User).where(User.phone == "+919800001111"))
    if bride is None:
        bride = User(
            phone="+919800001111",
            email="bride@shunya.test",
            full_name="Ananya Verma (Bride)",
            role_id=roles["bride"].id,
            is_active=True,
            phone_verified=True,
            email_verified=True,
        )
        db.add(bride)
        db.flush()
        db.add(WeddingMembership(wedding_id=w1.id, user_id=bride.id, member_role="bride", is_active=True))

    groom = db.scalar(select(User).where(User.phone == "+919800002222"))
    if groom is None:
        groom = User(
            phone="+919800002222",
            email="groom@shunya.test",
            full_name="Vikram Singh (Groom)",
            role_id=roles["groom"].id,
            is_active=True,
            phone_verified=True,
            email_verified=True,
        )
        db.add(groom)
        db.flush()
        db.add(WeddingMembership(wedding_id=w1.id, user_id=groom.id, member_role="groom", is_active=True))

    guest = db.scalar(select(User).where(User.phone == "+919800003333"))
    if guest is None:
        guest = User(
            phone="+919800003333",
            email="guest@shunya.test",
            full_name="Rajesh Uncle (Guest)",
            role_id=roles["guest"].id,
            is_active=True,
            phone_verified=True,
            email_verified=True,
        )
        db.add(guest)
        db.flush()
        db.add(
            GuestProfile(
                wedding_id=w1.id,
                solver_guest_id=101,
                full_name="Rajesh Uncle",
                phone="+919800003333",
                email="guest@shunya.test",
                family_id="FAM-01",
                linked_user_id=guest.id,
            )
        )
        db.add(
            WeddingMembership(
                wedding_id=w1.id,
                user_id=guest.id,
                member_role="guest",
                solver_guest_id=101,
                rsvp_status="confirmed",
                is_active=True,
            )
        )

    # 6. Pending test invitations on W2 so users can also test full Invite + OTP onboarding
    test_invites = [
        ("RBEBR-TEST-0001", "bride", "Diya Kapoor", "diya@shunya.test", "+919800004444"),
        ("RBEGR-TEST-0001", "groom", "Kabir Malhotra", "kabir@shunya.test", "+919800005555"),
        ("RBEGU-TEST-0001", "guest", "Rajesh Uncle", "guest@shunya.test", "+919800003333"),
    ]
    for raw_code, inv_type, name, inv_email, inv_phone in test_invites:
        code_hash = hash_secret_value(raw_code)
        if db.scalar(select(Invitation).where(Invitation.code_hash == code_hash)) is None:
            db.add(
                Invitation(
                    organisation_id=org.id,
                    wedding_id=w2.id,
                    invite_type=inv_type,
                    intended_name=name,
                    intended_email=inv_email,
                    intended_phone=inv_phone,
                    code_hash=code_hash,
                    code_prefix=raw_code[:10],
                    status="pending",
                    expires_at=utc_now() + timedelta(days=30),
                    created_by_user_id=org_owner.id,
                )
            )

    db.commit()
