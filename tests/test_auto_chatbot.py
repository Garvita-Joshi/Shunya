"""Automated tests for Shunya Auto-Rickshaw Live-Event & Diplomacy Chatbot."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.app import app  # noqa: E402
from shaadi_solver import (  # noqa: E402
    Guest,
    SeatingProblem,
    SolverWeights,
    Table,
)

client = TestClient(app)


def _auth_headers() -> dict[str, str]:
    tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "org@shunya.test", "password": "12345"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _diplomacy_problem() -> SeatingProblem:
    return SeatingProblem(
        name="Auto Chatbot Diplomacy Venue",
        weights=SolverWeights(family_split=100, elderly_no_heater=50, guest_movement=200),
        guests=[
            Guest(id=101, name="Aarav Sharma", family_id="F1"),
            Guest(id=102, name="Meera Kapoor", family_id="F2"),
            Guest(id=103, name="Kabir Verma", family_id="F1", conflicts=[]),
            Guest(id=104, name="Rohan Singh", family_id="F3"),
            Guest(id=105, name="Dadi Amma", family_id="F1", elderly=True),
            Guest(id=106, name="Priya Sharma", family_id="F1"),
        ],
        tables=[
            Table(id=1, name="Heater Table 1", capacity=4, near_heater=True, draught_free=True, accessible=True),
            Table(id=2, name="Heater Table 2", capacity=4, near_heater=True, draught_free=True),
        ],
    )


def test_chatbot_status_endpoint():
    headers = _auth_headers()
    res = client.get("/api/chatbot/status", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert "provider" in body
    assert "update_table_facilities" in body["supported_intents"]
    assert "set_must_sit_with" in body["supported_intents"]

    # Calling /api/chatbot/command without session_id or problem auto-initialises default scenario
    auto_res = client.post(
        "/api/chatbot/command",
        headers=headers,
        json={"message": "Table 1 heater is broken"},
    )
    assert auto_res.status_code == 200
    auto_body = auto_res.json()
    assert auto_body["session_id"].startswith("sess-")
    assert auto_body["initialised_session"] is not None


def test_chatbot_cancel_heater_broken_and_diplomacy_pipeline():
    problem = _diplomacy_problem()

    # 1. Start session with a diplomatic business/rishta seat-together command
    r1 = client.post(
        "/api/chatbot/command",
        headers=_auth_headers(),
        json={
            "problem": problem.to_dict(),
            "message": "Iska rishta fix karne ke liye seat Aarav Sharma and Meera Kapoor together for a profitable business deal",
            "mode": "lexicographic",
        },
    )
    assert r1.status_code == 200
    b1 = r1.json()
    session_id = b1["session_id"]
    assert b1["action_results"][0]["event_type"] == "set_must_sit_with"
    assert b1["action_results"][0]["committed"] is True
    assigns1 = b1["latest_event_result"]["after_assignments"]
    assert assigns1["101"] == assigns1["102"]

    # 2. Sudden deterioration: relation between Meera Kapoor & Rohan Singh is bad -> separate
    r2 = client.post(
        "/api/chatbot/command",
        headers=_auth_headers(),
        json={
            "session_id": session_id,
            "message": "Relation between Meera Kapoor and Rohan Singh is not the same, cannot allocate near",
            "mode": "lexicographic",
        },
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert any(a["event_type"] == "upsert_relationship" and a["committed"] for a in b2["action_results"])
    assigns2 = b2["latest_event_result"]["after_assignments"]
    assert assigns2["102"] != assigns2["104"]

    # 3. Urgent facility fault: Table 1 heater is broken -> Dadi Amma (#105) moves cleanly to Table 2 (heated)
    r3 = client.post(
        "/api/chatbot/command",
        headers=_auth_headers(),
        json={
            "session_id": session_id,
            "message": "Table 1 heater is broken and not working",
            "mode": "weighted",
        },
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["action_results"][0]["event_type"] == "update_table_facilities"
    assert b3["action_results"][0]["committed"] is True
    updated_t1 = next(t for t in b3["latest_event_result"]["problem"]["tables"] if t["id"] == 1)
    assert updated_t1["near_heater"] is False
    assert "heater" not in updated_t1["facilities"]
    assert b3["latest_event_result"]["after_assignments"]["105"] == 2

    # 4. Urgent absence: Kabir Verma is not coming -> excluded completely
    r4 = client.post(
        "/api/chatbot/command",
        headers=_auth_headers(),
        json={
            "session_id": session_id,
            "message": "Kabir Verma is not coming, cancel him",
            "mode": "lexicographic",
        },
    )
    assert r4.status_code == 200
    b4 = r4.json()
    assert b4["action_results"][0]["event_type"] == "cancel_guest"
    assert b4["action_results"][0]["committed"] is True
    assert "103" not in b4["latest_event_result"]["after_assignments"]


def test_chatbot_ambiguous_first_name_triggers_clarification_without_mutating():
    problem = _diplomacy_problem()
    # Both Aarav Sharma (#101) and Priya Sharma (#106) share "Sharma"; test exact collision with duplicate first name
    problem.guests.append(Guest(id=107, name="Aarav Malhotra", family_id="F2"))

    res = client.post(
        "/api/chatbot/command",
        headers=_auth_headers(),
        json={
            "problem": problem.to_dict(),
            "message": "Aarav is not coming, cancel",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["ambiguities"]) >= 1
    assert body["action_results"] == []
