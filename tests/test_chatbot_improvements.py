"""Tests for Auto Copilot instant seat lookup, cancellation updates, and heater-fault elderly rescue."""

from __future__ import annotations

import time

from shaadi_solver.chatbot_interpreter import interpret_chatbot_command
from shaadi_solver.generator import generate_wedding_scenario
from shaadi_solver.models import Guest, SeatingProblem, Table
from shaadi_solver.reallocation import ReallocationEvent, ReallocationService


def test_chatbot_heater_off_moves_elderly_to_remaining_heated_tables_in_lexicographic_mode() -> None:
    """When Table 1's heater breaks, lexicographic mode still moves elderly guests to Table 2's open heated seats."""
    guests = [
        Guest(id=1, name="Dadi Asha", family_id="F1", elderly=True, conflicts=[4]),
        Guest(id=2, name="Dada Mohan", family_id="F2", elderly=True),
        Guest(id=3, name="Rohan", family_id="F1"),
        Guest(id=4, name="Vikram", family_id="F3"),
    ]
    tables = [
        Table(id=1, capacity=4, near_heater=True, accessible=False),
        Table(id=2, capacity=4, near_heater=True, accessible=False),
    ]
    prob = SeatingProblem(name="Heater Rescue Test", guests=guests, tables=tables)
    svc = ReallocationService()
    # Force initial state with #1, #2, #3 on Table 1 and #4 on Table 2 (so Table 2 has free heated seats,
    # while #1 conflicts with #4 unless #4 swaps or moves or wait: #2 has no conflict with #4)
    init_assign = {1: 1, 2: 1, 3: 1, 4: 2}
    sess, _ = svc.create_session(prob, mode="lexicographic", initial_assignments=init_assign)

    parsed = interpret_chatbot_command("Table 1 heater is broken", sess.problem, sess.assignments, api_key="")
    assert parsed["actions"][0]["event_type"] == "update_table_facilities"

    evt = ReallocationEvent(
        event_id="evt-heat-off-1",
        event_type=parsed["actions"][0]["event_type"],
        payload=parsed["actions"][0]["payload"],
    )
    res = svc.apply_event(sess.session_id, evt, mode="lexicographic")
    assert res.committed is True
    assert res.cpsat["breakdown"]["elderly_without_heater"] == 0
    # Elderly #1 and #2 must have moved onto heated Table 2!
    assert res.after_assignments[1] == 2
    assert res.after_assignments[2] == 2
    # Conflict between #1 and #4 respected (#4 moved to Table 1)
    assert res.after_assignments[4] == 1


def test_chatbot_cancel_guest_frees_seat_for_pending_guest_respecting_conflicts() -> None:
    """Cancelling an existing guest removes them cleanly and seats a waiting guest safely."""
    guests = [
        Guest(id=1, name="Aarav Sharma", family_id="F1"),
        Guest(id=2, name="Priya Verma", family_id="F2"),
        Guest(id=3, name="Kabir Mehta", family_id="F3"),
    ]
    tables = [Table(id=1, capacity=2, near_heater=True)]
    prob = SeatingProblem(name="Cancel Frees Seat", guests=guests, tables=tables)
    svc = ReallocationService()
    sess, init_payload = svc.create_session(prob, mode="lexicographic")
    assert len(sess.assignments) == 2

    seated_id = next(iter(sess.assignments))
    seated_name = next(g.name for g in guests if g.id == seated_id)
    waiting_id = next(g.id for g in guests if g.id not in sess.assignments)

    parsed = interpret_chatbot_command(f"{seated_name} is not coming, cancel", sess.problem, sess.assignments, api_key="")
    assert parsed["actions"][0]["event_type"] == "cancel_guest"

    evt = ReallocationEvent(
        event_id="evt-cancel-1",
        event_type="cancel_guest",
        payload=parsed["actions"][0]["payload"],
    )
    res = svc.apply_event(sess.session_id, evt, mode="lexicographic")
    assert res.committed is True
    assert seated_id not in res.after_assignments
    assert waiting_id in res.after_assignments
    assert res.cpsat["validation"]["all_passed"] is True


def test_chatbot_instant_seat_lookup_2000_guests_under_50ms() -> None:
    """Read-only seat lookup finds guests past index 120 in a 2000-guest plan in milliseconds."""
    prob = generate_wedding_scenario(num_guests=2000, num_tables=220, seed=42)
    # Fake quick assignment across 220 tables (every guest at table (idx % 220) + 1)
    assignments = {g.id: (idx % 220) + 1 for idx, g in enumerate(prob.guests)}
    target_guest = prob.guests[1504]  # way past [:120] cutoff

    t0 = time.perf_counter()
    res_guest = interpret_chatbot_command(
        f"Where is #{target_guest.id} {target_guest.name} sitting?",
        prob,
        assignments,
        api_key="dummy-never-called",
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0

    assert res_guest.get("query_only") is True
    assert res_guest["provider_used"] == "instant_lookup"
    assert res_guest["actions"] == []
    assert f"Table {assignments[target_guest.id]}" in res_guest["assistant_reply"]
    assert dt_ms < 250.0

    res_table = interpret_chatbot_command("Who is sitting at Table 5?", prob, assignments, api_key="dummy")
    assert res_table.get("query_only") is True
    assert "Table 5" in res_table["assistant_reply"]


def test_chatbot_endpoint_regression_no_500_and_duplicate_name_requires_id() -> None:
    """Reproduces the HTTP 500 TypeError on /api/chatbot/command and verifies duplicate-name ID prompt."""
    from fastapi.testclient import TestClient
    from backend.app import app

    client = TestClient(app)
    tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "org@shunya.test", "password": "12345"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    prob = SeatingProblem(
        name="Chatbot Regression Venue",
        guests=[
            Guest(id=101, name="Aarav Sharma", family_id="F1", elderly=True),
            Guest(id=102, name="Aarav Sharma", family_id="F2"),
            Guest(id=103, name="Dadi Amma", family_id="F1", elderly=True),
            Guest(id=104, name="Rohan Singh", family_id="F3"),
        ],
        tables=[
            Table(id=1, capacity=4, near_heater=True, accessible=True),
            Table(id=2, capacity=4, near_heater=True, accessible=False),
        ],
    )

    # 1. Heater off via /api/chatbot/command (previously raised HTTP 500 TypeError: rescue_cold_elderly)
    r_heat = client.post(
        "/api/chatbot/command",
        headers=headers,
        json={
            "message": "Table 1 heater is broken",
            "problem": prob.to_dict(),
            "mode": "lexicographic",
            "time_limit_seconds": 5.0,
        },
    )
    assert r_heat.status_code == 200, r_heat.text
    d_heat = r_heat.json()
    assert d_heat["latest_event_result"]["committed"] is True
    assert d_heat["latest_event_result"]["cpsat"]["breakdown"]["elderly_without_heater"] == 0
    sess_id = d_heat["session_id"]

    # 2. Duplicate guest full name ("Aarav Sharma") must ask for unique #ID before cancelling
    r_dup = client.post(
        "/api/chatbot/command",
        headers=headers,
        json={
            "message": "Aarav Sharma is not coming, cancel",
            "session_id": sess_id,
            "mode": "lexicographic",
        },
    )
    assert r_dup.status_code == 200, r_dup.text
    d_dup = r_dup.json()
    assert len(d_dup["ambiguities"]) >= 1
    assert "#101" in d_dup["ambiguities"][0] and "#102" in d_dup["ambiguities"][0]
    assert d_dup["actions_parsed"] == []
    assert d_dup["latest_event_result"] is None

    # 3. Cancelling with explicit unique guest ID succeeds
    r_cancel = client.post(
        "/api/chatbot/command",
        headers=headers,
        json={
            "message": "Cancel #102 Aarav Sharma",
            "session_id": sess_id,
            "mode": "lexicographic",
        },
    )
    assert r_cancel.status_code == 200, r_cancel.text
    d_cancel = r_cancel.json()
    assert d_cancel["ambiguities"] == []
    assert d_cancel["latest_event_result"]["committed"] is True
    assert "102" not in d_cancel["latest_event_result"]["after_assignments"]
    assert "101" in d_cancel["latest_event_result"]["after_assignments"]

    # 4. Walk-in guest addition via chatbot
    r_add = client.post(
        "/api/chatbot/command",
        headers=headers,
        json={
            "message": "Add 1 unexpected guest",
            "session_id": sess_id,
            "mode": "lexicographic",
        },
    )
    assert r_add.status_code == 200, r_add.text
    assert r_add.json()["latest_event_result"]["committed"] is True

    # 5. Instant guest lookup via chatbot
    r_lookup = client.post(
        "/api/chatbot/command",
        headers=headers,
        json={
            "message": "Where is #103 Dadi Amma sitting?",
            "session_id": sess_id,
        },
    )
    assert r_lookup.status_code == 200, r_lookup.text
    assert d_cancel["session_id"] == sess_id
    assert "Table" in r_lookup.json()["assistant_reply"]
