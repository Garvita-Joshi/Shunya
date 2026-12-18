"""Comprehensive tests for all 5 sparse seating diplomacy & protocol constraints."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import app
from shaadi_solver import (
    DiplomacyRule,
    Guest,
    ReallocationEvent,
    ReallocationService,
    SeatingProblem,
    SolverWeights,
    Table,
    evaluate_solution,
    solve_cpsat,
    solve_greedy,
    validate_and_diagnose,
    validate_hard_constraints,
)
from shaadi_solver.generator import generate_wedding_scenario


def _build_zoned_problem(rules: list[DiplomacyRule] | None = None) -> SeatingProblem:
    """24 guests across 4 zoned tables (North Wing & South Wing, Front & Back)."""
    tables = [
        Table(id=1, name="North Front 1", capacity=8, accessible=True, near_heater=True, draught_free=True, distance_from_stage=1, zone="North Wing"),
        Table(id=2, name="North Back 2", capacity=8, accessible=False, near_heater=False, draught_free=True, distance_from_stage=2, zone="North Wing"),
        Table(id=3, name="South Front 3", capacity=8, accessible=True, near_heater=True, draught_free=True, distance_from_stage=1, zone="South Wing"),
        Table(id=4, name="South Back 4", capacity=8, accessible=False, near_heater=False, draught_free=True, distance_from_stage=3, zone="South Wing"),
    ]
    guests = [
        # Bride's maternal family (4 guests)
        Guest(id=1, name="Maternal Uncle A", family_id="BrideMaternal"),
        Guest(id=2, name="Maternal Aunt B", family_id="BrideMaternal"),
        Guest(id=3, name="Maternal Cousin C", family_id="BrideMaternal"),
        Guest(id=4, name="Maternal Cousin D", family_id="BrideMaternal"),
        # Bride's immediate family (3 guests)
        Guest(id=5, name="Bride Father", family_id="BrideImmediate", vip=True),
        Guest(id=6, name="Bride Mother", family_id="BrideImmediate", vip=True),
        Guest(id=7, name="Bride Brother", family_id="BrideImmediate"),
        # Groom's immediate family (3 guests)
        Guest(id=8, name="Groom Father", family_id="GroomImmediate", vip=True),
        Guest(id=9, name="Groom Mother", family_id="GroomImmediate", vip=True),
        Guest(id=10, name="Groom Sister", family_id="GroomImmediate"),
        # Sparse businessmen (only 4 guests tagged — rest of wedding has zero profession tags!)
        Guest(id=11, name="Vikram Sethi (CEO)", family_id="BizA", social_groups=["Businessmen"]),
        Guest(id=12, name="Rohan Goenka (Founder)", family_id="BizB", social_groups=["Businessmen"]),
        Guest(id=13, name="Neha Jindal (Investor)", family_id="BizC", social_groups=["Businessmen"]),
        Guest(id=14, name="Arjun Mittal (Director)", family_id="BizD", social_groups=["Businessmen"]),
        # Sensitive / disputing factions
        Guest(id=15, name="Sharma Elder 1", family_id="SharmaFaction"),
        Guest(id=16, name="Sharma Elder 2", family_id="SharmaFaction"),
        Guest(id=17, name="Verma Elder 1", family_id="VermaFaction"),
        Guest(id=18, name="Verma Elder 2", family_id="VermaFaction"),
        # Dignitaries
        Guest(id=19, name="Hon. Minister Rao", family_id="Dignitary1", vip=True),
        Guest(id=20, name="Judge Mehta", family_id="Dignitary2", vip=True),
        # Regular untagged guests
        Guest(id=21, name="Friend 1", family_id="Friends"),
        Guest(id=22, name="Friend 2", family_id="Friends"),
        Guest(id=23, name="Friend 3", family_id="Friends"),
        Guest(id=24, name="Friend 4", family_id="Friends"),
    ]
    return SeatingProblem(
        name="Diplomacy Test Wedding",
        guests=guests,
        tables=tables,
        weights=SolverWeights(family_split=100, elderly_no_heater=50, guest_movement=200, vip_distance=0),
        diplomacy_rules=rules or [],
    )


def test_rule1_must_sit_together_sparse_businessmen_hard_and_soft():
    # Hard: 4 businessmen from different families must share one table
    rule_hard = DiplomacyRule(
        id="dip-biz-hard",
        rule_type="must_sit_together",
        label="Businessmen circle together",
        enforcement="hard",
        weight=200,
        source_guest_ids=[11, 12, 13, 14],
    )
    prob = _build_zoned_problem([rule_hard])
    for sol in (solve_cpsat(prob, time_limit_seconds=5.0), solve_greedy(prob)):
        assert sol.feasible is True
        biz_tables = {sol.assignments[g] for g in [11, 12, 13, 14]}
        assert len(biz_tables) == 1
        assert sol.breakdown.diplomacy_rules_satisfied == 1
        assert sol.breakdown.diplomacy_rules_total == 1
        assert sol.breakdown.diplomacy_penalty == 0
        val = validate_hard_constraints(prob, sol.assignments, include_phase2=True)
        assert val["all_passed"] is True
        dip_check = next(c for c in val["checks"] if c["id"] == "diplomacy_rules")
        assert dip_check["passed"] is True

    # Soft: two families combined via source_group + target_family_id
    rule_soft = DiplomacyRule(
        id="dip-biz-soft",
        rule_type="must_sit_together",
        label="Businessmen soft circle",
        enforcement="soft",
        weight=180,
        source_group="Businessmen",
    )
    prob_soft = _build_zoned_problem([rule_soft])
    sol_soft = solve_cpsat(prob_soft, time_limit_seconds=5.0)
    assert sol_soft.feasible is True
    assert len({sol_soft.assignments[g] for g in [11, 12, 13, 14]}) == 1
    assert sol_soft.breakdown.diplomacy_penalty == 0


def test_rule2_must_stay_separate_group_vs_group():
    rule = DiplomacyRule(
        id="dip-sep",
        rule_type="must_stay_separate",
        label="Sharma vs Verma never share a table",
        enforcement="hard",
        weight=250,
        source_family_id="SharmaFaction",
        target_family_id="VermaFaction",
    )
    prob = _build_zoned_problem([rule])
    for sol in (solve_cpsat(prob, time_limit_seconds=5.0), solve_greedy(prob)):
        assert sol.feasible is True
        sharma_t = {sol.assignments[15], sol.assignments[16]}
        verma_t = {sol.assignments[17], sol.assignments[18]}
        assert sharma_t.isdisjoint(verma_t)
        assert sol.breakdown.diplomacy_rules_satisfied == 1

    # Independent validator catches violation when manually forced onto same table
    bad_assign = dict(sol.assignments)
    bad_assign[17] = bad_assign[15]
    val = validate_hard_constraints(prob, bad_assign, include_phase2=True)
    assert val["all_passed"] is False
    dip_check = next(c for c in val["checks"] if c["id"] == "diplomacy_rules")
    assert dip_check["passed"] is False


def test_rule3_prefer_proximity_same_venue_zone():
    rule = DiplomacyRule(
        id="dip-prox",
        rule_type="prefer_proximity",
        label="Bride & Groom immediate families nearby",
        enforcement="soft",
        weight=150,
        source_family_id="BrideImmediate",
        target_family_id="GroomImmediate",
    )
    prob = _build_zoned_problem([rule])
    sol = solve_cpsat(prob, time_limit_seconds=5.0)
    assert sol.feasible is True
    zone_map = prob.venue_zone_buckets()
    bride_zones = {zone_map[sol.assignments[g]] for g in [5, 6, 7]}
    groom_zones = {zone_map[sol.assignments[g]] for g in [8, 9, 10]}
    assert bride_zones == groom_zones
    assert sol.breakdown.diplomacy_penalty == 0
    assert sol.breakdown.diplomacy_rules_satisfied == 1


def test_rule4_keep_distance_different_venue_zones():
    rule_hard = DiplomacyRule(
        id="dip-dist-hard",
        rule_type="keep_distance",
        label="Sharma & Verma in opposite wings",
        enforcement="hard",
        weight=200,
        source_family_id="SharmaFaction",
        target_family_id="VermaFaction",
    )
    prob = _build_zoned_problem([rule_hard])
    for sol in (solve_cpsat(prob, time_limit_seconds=5.0), solve_greedy(prob)):
        assert sol.feasible is True
        zone_map = prob.venue_zone_buckets()
        sharma_z = {zone_map[sol.assignments[15]], zone_map[sol.assignments[16]]}
        verma_z = {zone_map[sol.assignments[17]], zone_map[sol.assignments[18]]}
        assert sharma_z.isdisjoint(verma_z)
        assert sol.breakdown.diplomacy_rules_satisfied == 1


def test_rule5_vip_protocol_pinned_zone_and_front_row():
    # Case A: Pinned table
    r_pin = DiplomacyRule(
        id="dip-vip-pin",
        rule_type="vip_protocol",
        label="Minister pinned to Table 1",
        enforcement="hard",
        source_guest_ids=[19],
        pinned_table_id=1,
    )
    # Case B: Priority zone
    r_zone = DiplomacyRule(
        id="dip-vip-zone",
        rule_type="vip_protocol",
        label="Judge in South Wing",
        enforcement="hard",
        source_guest_ids=[20],
        target_zones=["South Wing"],
    )
    # Case C: Front-row stage priority
    r_front = DiplomacyRule(
        id="dip-vip-front",
        rule_type="vip_protocol",
        label="Parents in front row",
        enforcement="soft",
        weight=160,
        source_guest_ids=[5, 6, 8, 9],
    )
    prob = _build_zoned_problem([r_pin, r_zone, r_front])
    sol = solve_cpsat(prob, time_limit_seconds=5.0)
    assert sol.feasible is True
    assert sol.assignments[19] == 1
    assert sol.assignments[20] in (3, 4)
    table_map = prob.table_map()
    for gid in [5, 6, 8, 9]:
        assert table_map[sol.assignments[gid]].distance_from_stage == 1
    assert sol.breakdown.diplomacy_rules_satisfied == 3
    assert sol.breakdown.diplomacy_penalty == 0


def test_all_five_diplomacy_rules_combined_and_exact_objective_match():
    rules = [
        DiplomacyRule(
            id="r1",
            rule_type="must_sit_together",
            label="Businessmen table",
            enforcement="hard",
            source_guest_ids=[11, 12, 13, 14],
        ),
        DiplomacyRule(
            id="r2",
            rule_type="must_stay_separate",
            label="Maternal vs Businessmen separate",
            enforcement="hard",
            source_family_id="BrideMaternal",
            target_group="Businessmen",
        ),
        DiplomacyRule(
            id="r3",
            rule_type="prefer_proximity",
            label="Bride & Groom immediate families same wing",
            enforcement="soft",
            weight=140,
            source_family_id="BrideImmediate",
            target_family_id="GroomImmediate",
        ),
        DiplomacyRule(
            id="r4",
            rule_type="keep_distance",
            label="Sharma & Verma opposite wings",
            enforcement="hard",
            source_family_id="SharmaFaction",
            target_family_id="VermaFaction",
        ),
        DiplomacyRule(
            id="r5",
            rule_type="vip_protocol",
            label="Dignitaries front row",
            enforcement="hard",
            source_guest_ids=[19, 20],
        ),
    ]
    prob = _build_zoned_problem(rules)
    sol = solve_cpsat(prob, time_limit_seconds=5.0)
    assert sol.feasible is True
    assert sol.status == "OPTIMAL"
    viols, bd = evaluate_solution(prob, sol.assignments)
    assert viols == []
    assert sol.objective_value == float(bd.total_penalty)
    assert bd.diplomacy_rules_satisfied == 5
    assert bd.diplomacy_rules_total == 5
    assert bd.diplomacy_penalty == 0


def test_presolve_diagnostics_for_impossible_hard_diplomacy_rules():
    # Group too large (> table capacity 8)
    prob_big = _build_zoned_problem([
        DiplomacyRule(
            id="too-big",
            rule_type="must_sit_together",
            label="10 guests together",
            enforcement="hard",
            source_guest_ids=list(range(1, 11)),
        )
    ])
    diags = validate_and_diagnose(prob_big)
    assert any(d.code == "DIPLOMACY_GROUP_TOO_LARGE" for d in diags)

    # Internal conflict inside must_sit_together
    prob_conf = _build_zoned_problem([
        DiplomacyRule(
            id="int-conf",
            rule_type="must_sit_together",
            label="Conflicting pair together",
            enforcement="hard",
            source_guest_ids=[1, 2],
        )
    ])
    prob_conf.guests[0].conflicts = [2]
    diags_conf = validate_and_diagnose(prob_conf)
    assert any(d.code == "DIPLOMACY_INTERNAL_CONFLICT" for d in diags_conf)

    # VIP pinned to unavailable table
    prob_pin = _build_zoned_problem([
        DiplomacyRule(
            id="bad-pin",
            rule_type="vip_protocol",
            label="Bad table pin",
            enforcement="hard",
            source_guest_ids=[19],
            pinned_table_id=999,
        )
    ])
    diags_pin = validate_and_diagnose(prob_pin)
    assert any(d.code == "DIPLOMACY_VIP_TABLE_UNAVAILABLE" for d in diags_pin)


def test_phase2_live_upsert_and_remove_diplomacy_rule():
    prob = _build_zoned_problem()
    svc = ReallocationService()
    session, init_payload = svc.create_session(prob, mode="lexicographic", time_limit_seconds=5.0)
    assert init_payload["cpsat"]["feasible"] is True

    # Upsert a hard diplomacy rule mid-event
    res_up = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_type="upsert_diplomacy_rule",
            payload={
                "rule": {
                    "id": "live-biz",
                    "rule_type": "must_sit_together",
                    "label": "Live Businessmen Table",
                    "enforcement": "hard",
                    "source_guest_ids": [11, 12, 13, 14],
                }
            },
        ),
        mode="lexicographic",
        time_limit_seconds=5.0,
    )
    assert res_up.committed is True
    assert len({res_up.after_assignments[g] for g in [11, 12, 13, 14]}) == 1

    # Remove the rule cleanly
    res_rem = svc.apply_event(
        session.session_id,
        ReallocationEvent(
            event_type="remove_diplomacy_rule",
            payload={"rule_id": "live-biz"},
        ),
        mode="lexicographic",
        time_limit_seconds=5.0,
    )
    assert res_rem.committed is True
    assert len(res_rem.committed_problem.diplomacy_rules) == 0


def test_api_schema_exposes_diplomacy_metadata_and_400_guest_scale():
    client = TestClient(app)
    resp = client.get("/api/platform/schema")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body["diplomacy_rule_types"]) == {
        "must_sit_together",
        "must_stay_separate",
        "prefer_proximity",
        "keep_distance",
        "vip_protocol",
    }
    assert "must_sit_together" in body["diplomacy_rule_metadata"]

    # 400-guest scale with sparse diplomacy rules solves cleanly and fast
    prob400 = generate_wedding_scenario(num_guests=400, num_tables=44, table_capacity=10, seed=4004)
    # Assign 2 explicit wings across the 44 tables
    for idx, t in enumerate(prob400.tables):
        t.zone = "North Wing" if idx < 22 else "South Wing"
    fam_keys = list(prob400.families().keys())
    g_ids = [g.id for g in prob400.active_guests() if not g.wheelchair and not g.grandparent]
    prob400.diplomacy_rules = [
        DiplomacyRule(
            id="scale-biz",
            rule_type="must_sit_together",
            label="4 Businessmen",
            enforcement="hard",
            source_guest_ids=g_ids[:4],
        ),
        DiplomacyRule(
            id="scale-dist",
            rule_type="keep_distance",
            label="Two families opposite wings",
            enforcement="soft",
            weight=150,
            source_family_id=fam_keys[0],
            target_family_id=fam_keys[1],
        ),
        DiplomacyRule(
            id="scale-vip",
            rule_type="vip_protocol",
            label="Top VIP front row",
            enforcement="soft",
            weight=160,
            source_guest_ids=[g_ids[5]],
        ),
    ]
    sol400 = solve_cpsat(prob400, time_limit_seconds=8.0)
    assert sol400.feasible is True
    assert len({sol400.assignments[g] for g in g_ids[:4]}) == 1
    val400 = validate_hard_constraints(prob400, sol400.assignments, include_phase2=True)
    assert val400["all_passed"] is True
