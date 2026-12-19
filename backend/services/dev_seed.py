"""Development-only test account seeder for local testing (strictly disabled outside development)."""

from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.core.security import hash_password, hash_secret_value, verify_password
from backend.models import (
    BudgetItem,
    EmployeeAssignment,
    EmployeeProfile,
    FamilyGroup,
    FunctionGuestInvitation,
    GuestProfile,
    Invitation,
    Notification,
    Organisation,
    OrganisationMembership,
    SeatingPreference,
    SupportTicket,
    SupportTicketMessage,
    User,
    Wedding,
    WeddingAnnouncement,
    WeddingBudget,
    WeddingFunction,
    WeddingMembership,
    WeddingTask,
    WeddingVendor,
    WeddingVenue,
    allocate_next_employee_code,
    seed_roles_and_permissions,
)
from backend.services.auth_service import utc_now

DEV_TEST_PASSWORD = "12345"

DEV_TEST_ACCOUNTS = {
    "organisation": {"email": "org@shunya.test", "org_code": "RBE", "password": DEV_TEST_PASSWORD},
    "employee": {"employee_code": "RBE-0001", "email": "employee@shunya.test", "password": DEV_TEST_PASSWORD},
    "bride": {
        "phone": "+919800001111",
        "email": "bride@shunya.test",
        "password": DEV_TEST_PASSWORD,
        "invite_code": "RBEBR-TEST-0001",
    },
    "groom": {
        "phone": "+919800002222",
        "email": "groom@shunya.test",
        "password": DEV_TEST_PASSWORD,
        "invite_code": "RBEGR-TEST-0001",
    },
    "guest": {
        "phone": "+919800003333",
        "email": "guest@shunya.test",
        "password": DEV_TEST_PASSWORD,
        "invite_code": "RBEGU-TEST-0001",
    },
}


def seed_dev_test_accounts(db: Session, settings: Settings | None = None) -> None:
    """Idempotently seed local test accounts strictly when APP_ENV=development."""
    cfg = settings or get_settings()
    if cfg.app_env != "development":
        return

    roles = seed_roles_and_permissions(db)
    pw_hash = hash_password(DEV_TEST_PASSWORD)

    # Ensure any previously pending org in dev is ready for immediate use
    for pending_org in db.scalars(select(Organisation).where(Organisation.approval_status == "PENDING_APPROVAL")).all():
        pending_org.approval_status = "APPROVED"
        pending_org.approved_at = utc_now()

    # 1. Test Approved Organisation (RBE)
    org = db.scalar(select(Organisation).where(Organisation.org_code == "RBE"))
    if org is None:
        org = Organisation(
            name="Royal Bandhan Events",
            org_code="RBE",
            city="Jaipur",
            contact_email="org@shunya.test",
            contact_phone="+919800000000",
            approval_status="APPROVED",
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

    # 5. Pre-onboarded Bride, Groom, and Guest for Password Sign In on W1
    bride = db.scalar(select(User).where(User.phone == "+919800001111"))
    if bride is None:
        bride = User(
            phone="+919800001111",
            email="bride@shunya.test",
            full_name="Ananya Verma (Bride)",
            password_hash=pw_hash,
            role_id=roles["bride"].id,
            is_active=True,
            phone_verified=True,
            email_verified=True,
        )
        db.add(bride)
        db.flush()
        db.add(WeddingMembership(wedding_id=w1.id, user_id=bride.id, member_role="bride", is_active=True))
    elif not bride.password_hash:
        bride.password_hash = pw_hash

    groom = db.scalar(select(User).where(User.phone == "+919800002222"))
    if groom is None:
        groom = User(
            phone="+919800002222",
            email="groom@shunya.test",
            full_name="Vikram Singh (Groom)",
            password_hash=pw_hash,
            role_id=roles["groom"].id,
            is_active=True,
            phone_verified=True,
            email_verified=True,
        )
        db.add(groom)
        db.flush()
        db.add(WeddingMembership(wedding_id=w1.id, user_id=groom.id, member_role="groom", is_active=True))
    elif not groom.password_hash:
        groom.password_hash = pw_hash

    guest = db.scalar(select(User).where(User.phone == "+919800003333"))
    if guest is None:
        guest = User(
            phone="+919800003333",
            email="guest@shunya.test",
            full_name="Rajesh Uncle (Guest)",
            password_hash=pw_hash,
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
    elif not guest.password_hash:
        guest.password_hash = pw_hash

    # 6. Pending test invitations on W2 so users can also test Invite + Password onboarding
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

    # 7. Seed Phase D sample tasks, family member, seating preference, announcement, ticket & notifications
    if db.scalar(select(GuestProfile).where(GuestProfile.wedding_id == w1.id, GuestProfile.solver_guest_id == 102)) is None:
        db.add(
            GuestProfile(
                wedding_id=w1.id,
                solver_guest_id=102,
                full_name="Sunita Auntie",
                phone="+919800003334",
                family_id="FAM-01",
            )
        )

    if emp_user is not None and db.scalar(select(WeddingTask).where(WeddingTask.wedding_id == w1.id)) is None:
        db.add_all(
            [
                WeddingTask(
                    organisation_id=org.id,
                    wedding_id=w1.id,
                    assigned_to_user_id=emp_user.id,
                    title="Finalise wheelchair-accessible VIP table layout",
                    description="Confirm 2 wheelchair bays and draught-free heaters for Sharma elders.",
                    priority="high",
                    status="in_progress",
                    due_date="2026-11-18",
                    created_by_user_id=org_owner.id,
                ),
                WeddingTask(
                    organisation_id=org.id,
                    wedding_id=w1.id,
                    assigned_to_user_id=emp_user.id,
                    title="Confirm Sangeet stage sound check",
                    description="Verify AV vendor setup at Surya Mahal Courtyard.",
                    priority="medium",
                    status="completed",
                    due_date="2026-11-15",
                    completed_at=utc_now(),
                    created_by_user_id=org_owner.id,
                ),
            ]
        )

    if db.scalar(select(SeatingPreference).where(SeatingPreference.wedding_id == w1.id)) is None:
        db.add(
            SeatingPreference(
                wedding_id=w1.id,
                guest_name="Rajesh Uncle & Family",
                submitted_by_user_id=bride.id,
                family_grouping_note="Seat entire FAM-01 family together near main stage",
                elderly_comfort=True,
                wheelchair_accessible=False,
                conflict_note="Keep separate from Uncle Rakesh",
                status="reviewed",
            )
        )

    if db.scalar(select(WeddingAnnouncement).where(WeddingAnnouncement.wedding_id == w1.id)) is None:
        db.add(
            WeddingAnnouncement(
                organisation_id=org.id,
                wedding_id=w1.id,
                author_user_id=org_owner.id,
                author_role="organisation",
                author_name=org_owner.full_name,
                title="Welcome to Ananya & Vikram's Royal Celebration!",
                body="Sangeet begins at 7:30 PM at Surya Mahal Courtyard. Shuttle cars depart from Rambagh Gate at 7:00 PM.",
                audience="all",
            )
        )

    if db.scalar(select(SupportTicket).where(SupportTicket.ticket_code == "SHN-0001")) is None:
        t = SupportTicket(
            ticket_code="SHN-0001",
            organisation_id=org.id,
            wedding_id=w1.id,
            created_by_user_id=guest.id,
            creator_role="guest",
            category="seating",
            subject="Confirm family seating together at Reception",
            description="Could you please confirm that Rajesh Uncle and Sunita Auntie are seated at the same table?",
            priority="medium",
            status="open",
            assigned_employee_user_id=emp_user.id if emp_user else None,
            solver_guest_id=101,
        )
        db.add(t)
        db.flush()
        db.add(
            SupportTicketMessage(
                ticket_id=t.id,
                sender_user_id=guest.id,
                sender_role="guest",
                sender_name=guest.full_name,
                message=t.description,
            )
        )

    if db.scalar(select(Notification).where(Notification.user_id == org_owner.id)) is None:
        for uid, ttl, msg in [
            (org_owner.id, "New support ticket SHN-0001", "Rajesh Uncle asked to confirm family seating for Reception."),
            (bride.id, "Welcome to your shared wedding dashboard", "Both Bride & Groom accounts share live wedding updates."),
            (guest.id, "Invitation confirmed", "Your invitation to Ananya & Vikram Royal Wedding is active."),
        ]:
            db.add(
                Notification(
                    user_id=uid,
                    organisation_id=org.id,
                    wedding_id=w1.id,
                    category="general",
                    title=ttl,
                    message=msg,
                )
            )
        if emp_user is not None:
            db.add(
                Notification(
                    user_id=emp_user.id,
                    organisation_id=org.id,
                    wedding_id=w1.id,
                    category="task",
                    title="Assigned task: Finalise VIP table layout",
                    message="High-priority seating task assigned for Ananya & Vikram Royal Wedding.",
                )
            )

    # 8. Seed Phase E operational records (venues, family group, function invites, vendor, budget)
    if db.scalar(select(WeddingVenue).where(WeddingVenue.wedding_id == w1.id)) is None:
        v1 = WeddingVenue(
            organisation_id=org.id,
            wedding_id=w1.id,
            name="Surya Mahal Courtyard",
            address="Bhawani Singh Road, Jaipur",
            venue_type="Courtyard",
            capacity=350,
            accessibility_info="Step-free ramp and valet drop-off",
        )
        v2 = WeddingVenue(
            organisation_id=org.id,
            wedding_id=w1.id,
            name="Rambagh Palace Lawns",
            address="Rambagh Circle, Jaipur",
            venue_type="Heritage Lawn",
            capacity=500,
            accessibility_info="Wheelchair golf-cart transfer from main porch",
        )
        db.add_all([v1, v2])
        db.flush()
        for fn in db.scalars(select(WeddingFunction).where(WeddingFunction.wedding_id == w1.id)).all():
            if "Sangeet" in fn.name:
                fn.venue_id = v1.id
                fn.expected_attendance = 220
            else:
                fn.venue_id = v2.id
                fn.expected_attendance = 420

    if db.scalar(select(FamilyGroup).where(FamilyGroup.wedding_id == w1.id, FamilyGroup.code == "FAM-01")) is None:
        fg = FamilyGroup(
            wedding_id=w1.id,
            code="FAM-01",
            family_name="Sharma & Verma Joint Family",
            representative_name="Rajesh Uncle",
            representative_phone="+919800003333",
            seating_preference_note="Keep senior family members near stage & draught-free perimeter",
        )
        db.add(fg)
        db.flush()
        for gp in db.scalars(select(GuestProfile).where(GuestProfile.wedding_id == w1.id, GuestProfile.family_id == "FAM-01")).all():
            gp.family_group_id = fg.id

    if db.scalar(select(FunctionGuestInvitation).where(FunctionGuestInvitation.wedding_id == w1.id)) is None:
        w1_fns = db.scalars(select(WeddingFunction).where(WeddingFunction.wedding_id == w1.id)).all()
        w1_guests = db.scalars(select(GuestProfile).where(GuestProfile.wedding_id == w1.id)).all()
        for fn in w1_fns:
            for gp in w1_guests:
                db.add(
                    FunctionGuestInvitation(
                        wedding_id=w1.id,
                        function_id=fn.id,
                        guest_profile_id=gp.id,
                        rsvp_status="accepted" if gp.solver_guest_id == 101 else "invited",
                        invited_by_user_id=org_owner.id,
                    )
                )

    if db.scalar(select(WeddingVendor).where(WeddingVendor.wedding_id == w1.id)) is None:
        caterer = WeddingVendor(
            organisation_id=org.id,
            wedding_id=w1.id,
            name="Jaipur Royal Feast Caterers",
            category="caterer",
            contact_person="Mahesh Maharaj",
            phone="+919829011223",
            services_provided="Rajasthani royal thali, live chaat counter, Jain menu",
            booking_status="booked",
            payment_status="advance_paid",
            agreed_amount_inr=850000,
            advance_amount_inr=300000,
            payment_due_date="2026-11-18",
        )
        db.add(caterer)
        db.flush()
        db.add(
            WeddingBudget(
                organisation_id=org.id,
                wedding_id=w1.id,
                total_planned_budget_inr=2500000,
                currency="INR",
                notes="Primary celebration budget for Jaipur venues & hospitality",
            )
        )
        db.add(
            BudgetItem(
                organisation_id=org.id,
                wedding_id=w1.id,
                vendor_id=caterer.id,
                category="catering",
                title="Royal Feast & Live Counters",
                planned_amount_inr=900000,
                estimated_amount_inr=850000,
                actual_amount_inr=850000,
                advance_paid_inr=300000,
                payment_status="advance_paid",
                payment_date="2026-11-18",
            )
        )

    if not w1.assignments_json or w1.assignments_json.strip() in ("{}", "null", ""):
        seed_tables = [
            {
                "id": 1,
                "name": "Table 1 · Surya VIP",
                "capacity": 8,
                "near_heater": True,
                "accessible": True,
                "draught_free": True,
                "distance_from_stage": 1,
                "available": True,
                "zone": "VIP Stage Front",
            },
            {
                "id": 2,
                "name": "Table 2 · Heritage Courtyard",
                "capacity": 8,
                "near_heater": True,
                "accessible": False,
                "draught_free": True,
                "distance_from_stage": 2,
                "available": True,
                "zone": "Central Lawn",
            },
            {
                "id": 3,
                "name": "Table 3 · Peacock Pavilion",
                "capacity": 8,
                "near_heater": False,
                "accessible": True,
                "draught_free": False,
                "distance_from_stage": 3,
                "available": True,
                "zone": "Garden Pavilion",
            },
            {
                "id": 4,
                "name": "Table 4 · Jharokha Terrace",
                "capacity": 8,
                "near_heater": False,
                "accessible": False,
                "draught_free": True,
                "distance_from_stage": 4,
                "available": True,
                "zone": "Upper Terrace",
            },
        ]
        seed_guests = [
            {"id": 101, "name": "Rajesh Uncle", "family_id": "FAM-01", "elderly": True, "wheelchair": False},
            {"id": 102, "name": "Sunita Auntie", "family_id": "FAM-01", "elderly": True, "wheelchair": False},
            {"id": 103, "name": "Meera Bua", "family_id": "FAM-02", "elderly": False, "wheelchair": True},
            {"id": 104, "name": "Arjun Verma", "family_id": "FAM-02", "elderly": False, "wheelchair": False},
            {"id": 105, "name": "Naina Kapoor", "family_id": "FAM-03", "elderly": False, "wheelchair": False},
            {"id": 106, "name": "Rohan Malhotra", "family_id": "FAM-03", "elderly": False, "wheelchair": False},
        ]
        w1.problem_json = json.dumps({"name": w1.title, "guests": seed_guests, "tables": seed_tables})
        w1.assignments_json = json.dumps({"101": 1, "102": 1, "103": 1, "104": 2, "105": 3, "106": 3})
        w1.last_solver_summary_json = json.dumps(
            {
                "version": 1,
                "solver": "CP-SAT",
                "feasible": True,
                "status": "OPTIMAL",
                "total_penalty": 0,
                "solve_time_ms": 4.2,
                "guest_count": 6,
                "table_count": 4,
                "solved_at": utc_now().isoformat(),
            }
        )

    db.commit()


def disable_dev_test_accounts_outside_dev(db: Session, settings: Settings | None = None) -> int:
    """Safely deactivate any seeded SaaS test accounts still using DEV_TEST_PASSWORD outside development."""
    cfg = settings or get_settings()
    if cfg.app_env == "development":
        return 0

    now = utc_now()
    test_emails = [
        "org@shunya.test",
        "employee@shunya.test",
        "bride@shunya.test",
        "groom@shunya.test",
        "guest@shunya.test",
        "admin@shunya.test",
    ]
    users = db.scalars(select(User).where(User.email.in_(test_emails))).all()
    disabled = 0
    for user in users:
        if user.password_hash and verify_password(DEV_TEST_PASSWORD, user.password_hash):
            user.is_active = False
            user.password_hash = None
            user.token_version += 1
            emp = db.scalar(select(EmployeeProfile).where(EmployeeProfile.user_id == user.id))
            if emp is not None:
                emp.is_active = False
                emp.deactivated_at = emp.deactivated_at or now
            disabled += 1
    if disabled:
        db.commit()
    return disabled
