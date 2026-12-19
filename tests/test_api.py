"""API tests for the FastAPI Shaadi Seating Solver backend."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.app import app

client = TestClient(app)


def _auth_headers() -> dict[str, str]:
    tok = client.post(
        "/api/v1/auth/organisation/login",
        json={"email": "org@shunya.test", "password": "12345"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_health_and_presets():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}

    presets_res = client.get("/api/presets")
    assert presets_res.status_code == 200
    presets = presets_res.json()["presets"]
    ids = [p["id"] for p in presets]
    assert "level1_basic_10" in ids
    assert "level2_constraints_20" in ids
    assert "level3_medium_50" in ids
    assert "level4_scale_400" in ids


def test_compare_endpoint_level2():
    presets = client.get("/api/presets").json()["presets"]
    level2 = next(p["problem"] for p in presets if p["id"] == "level2_constraints_20")

    res = client.post("/api/compare", headers=_auth_headers(), json={"problem": level2})
    assert res.status_code == 200
    body = res.json()
    assert body["cpsat"]["feasible"] is True
    assert body["cpsat"]["breakdown"]["elderly_without_heater"] == 0
    assert body["cpsat"]["breakdown"]["total_penalty"] <= body["greedy"]["breakdown"]["total_penalty"]


def test_unexpected_arrivals_endpoint():
    presets = client.get("/api/presets").json()["presets"]
    level3 = next(p["problem"] for p in presets if p["id"] == "level3_medium_50")

    initial = client.post("/api/compare", headers=_auth_headers(), json={"problem": level3}).json()
    assert initial["cpsat"]["feasible"] is True

    sim = client.post(
        "/api/unexpected",
        headers=_auth_headers(),
        json={
            "problem": level3,
            "current_assignments": initial["cpsat"]["assignments"],
            "count": 5,
        },
    )
    assert sim.status_code == 200
    body = sim.json()
    assert len(body["added_guest_ids"]) == 5
    assert len(body["problem"]["guests"]) == 55
    assert body["cpsat"]["feasible"] is True


def test_root_serves_frontend_html():
    res = client.get("/")
    assert res.status_code == 200
    assert "Shaadi Seating Solver" in res.text


def test_phase1_all_seven_scenarios_and_endpoints():
    res = client.get("/api/phase1/scenarios")
    assert res.status_code == 200
    data = res.json()
    scenarios = data["scenarios"]
    assert len(scenarios) == 7

    by_id = {s["id"]: s["problem"] for s in scenarios}
    expected_ids = [
        "basic_allocation",
        "family_grouping",
        "accessibility",
        "guest_conflicts",
        "combined_constraints",
        "insufficient_capacity",
        "accessibility_failure",
    ]
    assert list(by_id.keys()) == expected_ids

    # Test single-solver endpoints on basic_allocation
    g_res = client.post("/api/phase1/solve/greedy", json={"problem": by_id["basic_allocation"]})
    assert g_res.status_code == 200
    assert g_res.json()["result"]["validation"]["all_passed"] is True

    c_res = client.post("/api/phase1/solve/cpsat", json={"problem": by_id["basic_allocation"]})
    assert c_res.status_code == 200
    assert c_res.json()["result"]["status"] == "OPTIMAL"
    assert c_res.json()["result"]["validation"]["all_passed"] is True

    # Test feasible scenarios (1..5)
    for sid in expected_ids[:5]:
        cmp_res = client.post("/api/phase1/compare", json={"problem": by_id[sid]})
        assert cmp_res.status_code == 200
        body = cmp_res.json()
        assert body["cpsat"]["status"] == "OPTIMAL"
        assert body["cpsat"]["validation"]["all_passed"] is True
        assert body["cpsat"]["allocated_count"] == len(by_id[sid]["guests"])
        assert body["cpsat"]["unallocated_guest_ids"] == []
        if body["greedy"]["feasible"]:
            assert body["greedy"]["validation"]["all_passed"] is True
            assert (
                body["cpsat"]["breakdown"]["total_penalty"]
                <= body["greedy"]["breakdown"]["total_penalty"]
            )

    # Specifically verify Scenario 2 (family grouping) & Scenario 5 (combined) optimality
    s2_cmp = client.post("/api/phase1/compare", json={"problem": by_id["family_grouping"]}).json()
    assert s2_cmp["cpsat"]["breakdown"]["family_splits"] == 0

    s5_cmp = client.post("/api/phase1/compare", json={"problem": by_id["combined_constraints"]}).json()
    assert s5_cmp["cpsat"]["breakdown"]["family_splits"] == 0
    assert s5_cmp["cpsat"]["breakdown"]["total_penalty"] < s5_cmp["greedy"]["breakdown"]["total_penalty"]

    # Test infeasible scenarios (6..7)
    for sid in expected_ids[5:]:
        cmp_res = client.post("/api/phase1/compare", json={"problem": by_id[sid]})
        assert cmp_res.status_code == 200
        body = cmp_res.json()
        assert body["cpsat"]["status"] == "INFEASIBLE"
        assert body["cpsat"]["proves_infeasibility"] is True
        assert body["cpsat"]["assignments"] == {}
        assert body["cpsat"]["validation"]["all_passed"] is False


def test_custom_dataset_generate_validate_and_solve():
    # Generate a custom dataset
    headers = _auth_headers()
    gen_res = client.post(
        "/api/datasets/generate",
        headers=headers,
        json={
            "name": "Custom Sangeet 24",
            "num_guests": 24,
            "num_tables": 3,
            "table_capacity": 10,
            "seed": 77,
        },
    )
    assert gen_res.status_code == 200
    gen_body = gen_res.json()
    assert gen_body["problem"]["name"] == "Custom Sangeet 24"
    assert gen_body["summary"]["guest_count"] == 24
    assert gen_body["summary"]["table_count"] == 3
    assert gen_body["summary"]["total_seats"] == 30

    # Validate the generated dataset
    val_res = client.post("/api/datasets/validate", headers=headers, json={"problem": gen_body["problem"]})
    assert val_res.status_code == 200
    assert val_res.json()["summary"]["guest_count"] == 24

    # Reject empty guests payload
    bad_res = client.post("/api/datasets/validate", headers=headers, json={"problem": {"guests": [], "tables": []}})
    assert bad_res.status_code == 400

    # Solve in Phase 1 and initialise in Phase 2 with the custom dataset
    p1_res = client.post("/api/phase1/compare", json={"problem": gen_body["problem"]})
    assert p1_res.status_code == 200
    assert p1_res.json()["cpsat"]["validation"]["all_passed"] is True

    p2_res = client.post(
        "/api/phase2/session/init",
        headers=headers,
        json={"problem": gen_body["problem"], "mode": "lexicographic", "time_limit_seconds": 5.0},
    )
    assert p2_res.status_code == 200
    assert p2_res.json()["cpsat"]["allocated_count"] == 24


def test_mega_wedding_2000_guests_api_generate_and_phase2():
    headers = _auth_headers()
    gen_res = client.post(
        "/api/datasets/generate",
        headers=headers,
        json={
            "name": "Royal Wedding 2200",
            "num_guests": 2200,
            "num_tables": 245,
            "table_capacity": 10,
            "seed": 2200,
        },
    )
    assert gen_res.status_code == 200
    body = gen_res.json()
    assert body["summary"]["guest_count"] == 2200
    assert body["summary"]["table_count"] == 245

    p2_res = client.post(
        "/api/phase2/session/init",
        headers=headers,
        json={"problem": body["problem"], "mode": "lexicographic", "time_limit_seconds": 8.0},
    )
    assert p2_res.status_code == 200
    init_body = p2_res.json()
    assert init_body["cpsat"]["feasible"] is True
    assert init_body["cpsat"]["validation"]["all_passed"] is True
    assert init_body["cpsat"]["allocated_count"] == 2200

