"""Modular dynamic reallocation service with idempotency, atomic commit, and rollback."""

from __future__ import annotations

import copy
import threading
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from .cpsat_solver import solve_cpsat
from .generator import create_unexpected_guests
from .greedy_solver import solve_greedy
from .models import (
    DIPLOMACY_RULE_TYPES,
    DiagnosticIssue,
    DiplomacyRule,
    Guest,
    SeatingProblem,
    SeatingSolution,
    SolverWeights,
    Table,
)
from .relationships import RelationshipEdge, RelationshipGroup
from .validator import evaluate_solution, validate_hard_constraints

PHASE2_DEFAULT_WEIGHTS = SolverWeights(
    family_split=100,
    elderly_no_heater=50,
    guest_movement=200,
    vip_distance=0,
)


def serialize_phase2_solution(
    problem: SeatingProblem, solution: SeatingSolution
) -> dict[str, Any]:
    """Attach independent 7-constraint Phase 2 validation and metrics to any solver output."""
    validation = validate_hard_constraints(
        problem,
        solution.assignments,
        include_phase2=True,
        heater_assignments=solution.heater_assignments,
    )
    payload = solution.to_dict()
    payload["validation"] = validation
    payload["allocated_count"] = validation["allocated_count"]
    payload["unallocated_guest_ids"] = validation["unallocated_guest_ids"]
    payload["hard_violation_count"] = validation["total_violations"]
    payload["complete_allocation"] = validation.get("complete_allocation", len(validation["unallocated_guest_ids"]) == 0)
    payload["proves_infeasibility"] = (
        solution.solver_name == "CP-SAT" and solution.status == "INFEASIBLE"
    )
    return payload


@dataclass
class ReallocationEvent:
    """Explicit event describing a dynamic wedding change."""

    event_type: str
    payload: dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: f"evt-{uuid.uuid4().hex[:10]}")


class SessionVersionConflictError(Exception):
    """Raised when optimistic concurrency check fails on a dynamic seating session."""

    def __init__(self, expected_version: int, current_version: int) -> None:
        self.expected_version = expected_version
        self.current_version = current_version
        super().__init__(
            f"Optimistic concurrency conflict: expected v{expected_version}, current state is v{current_version}."
        )


@dataclass
class ReallocationResult:
    """Outcome of attempting to apply a dynamic event to a seating session."""

    session_id: str
    event_id: str
    event_type: str
    committed: bool
    idempotent_replay: bool
    rolled_back: bool
    preserved_plan_valid_for_requested_change: bool
    message: str
    before_assignments: dict[int, int]
    after_assignments: dict[int, int]
    committed_problem: SeatingProblem
    version: int = 1
    greedy: Optional[dict[str, Any]] = None
    cpsat: Optional[dict[str, Any]] = None
    added_guest_ids: list[int] = field(default_factory=list)
    relocated_guest_ids: list[int] = field(default_factory=list)
    retained_guest_ids: list[int] = field(default_factory=list)
    before_relationship_score: int = 0
    after_relationship_score: int = 0
    diagnostics: list[DiagnosticIssue] = field(default_factory=list)
    unresolved_events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "version": self.version,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "committed": self.committed,
            "idempotent_replay": self.idempotent_replay,
            "rolled_back": self.rolled_back,
            "preserved_plan_valid_for_requested_change": self.preserved_plan_valid_for_requested_change,
            "message": self.message,
            "before_assignments": {
                str(k): v for k, v in sorted(self.before_assignments.items())
            },
            "after_assignments": {
                str(k): v for k, v in sorted(self.after_assignments.items())
            },
            "before_relationship_score": self.before_relationship_score,
            "after_relationship_score": self.after_relationship_score,
            "problem": self.committed_problem.to_dict(),
            "greedy": self.greedy,
            "cpsat": self.cpsat,
            "added_guest_ids": list(self.added_guest_ids),
            "relocated_guest_ids": list(self.relocated_guest_ids),
            "retained_guest_ids": list(self.retained_guest_ids),
            "diagnostics": [asdict(d) for d in self.diagnostics],
            "unresolved_events": list(self.unresolved_events),
        }


@dataclass
class SeatingSession:
    """In-memory state for an active Phase 2 dynamic seating plan."""

    session_id: str
    initial_problem: SeatingProblem
    initial_assignments: dict[int, int]
    problem: SeatingProblem
    assignments: dict[int, int]
    version: int = 1
    applied_events: dict[str, dict[str, Any]] = field(default_factory=dict)
    event_history: list[dict[str, Any]] = field(default_factory=list)
    unresolved_events: list[dict[str, Any]] = field(default_factory=list)
    arrival_counter: int = 0


class ReallocationService:
    """Manages Phase 2 seating sessions, idempotent event processing, optimistic concurrency, and atomic commits."""

    def __init__(self) -> None:
        self._sessions: dict[str, SeatingSession] = {}
        self._lock = threading.RLock()

    def get_session(self, session_id: str) -> SeatingSession:
        if session_id not in self._sessions:
            raise KeyError(f"Unknown seating session: {session_id}")
        return self._sessions[session_id]

    def create_session(
        self,
        problem: SeatingProblem,
        mode: str = "lexicographic",
        time_limit_seconds: float = 10.0,
        initial_assignments: Optional[dict[int, int]] = None,
        initial_heater_assignments: Optional[list[int]] = None,
    ) -> tuple[SeatingSession, dict[str, Any]]:
        """Solve an initial seating problem (or adopt a valid Pre-Event plan) and create a tracked session."""
        initial_copy = copy.deepcopy(problem)
        # Ensure clean initial weights if none specified
        if initial_copy.weights is None:
            initial_copy.weights = copy.deepcopy(PHASE2_DEFAULT_WEIGHTS)

        greedy_sol = solve_greedy(initial_copy)

        cpsat_sol: Optional[SeatingSolution] = None
        if initial_assignments is not None:
            active_ids = {g.id for g in initial_copy.active_guests()}
            norm_init = {
                int(k): int(v)
                for k, v in initial_assignments.items()
                if int(k) in active_ids and v is not None
            }
            norm_heaters = [int(tid) for tid in (initial_heater_assignments or [])]
            pre_val = validate_hard_constraints(
                initial_copy,
                norm_init,
                include_phase2=True,
                heater_assignments=norm_heaters,
            )
            if pre_val.get("all_passed"):
                _, breakdown = evaluate_solution(
                    initial_copy,
                    norm_init,
                    heater_assignments=norm_heaters,
                )
                unalloc_objs = [g for g in initial_copy.active_guests() if g.id not in norm_init]
                cpsat_sol = SeatingSolution(
                    solver_name="CP-SAT",
                    status="OPTIMAL" if not unalloc_objs else "FEASIBLE",
                    feasible=True,
                    assignments=norm_init,
                    solve_time_ms=0.0,
                    breakdown=breakdown,
                    hard_violations=[],
                    optimisation_mode=mode,
                    allocation_mode=initial_copy.event_config.allocation_mode,
                    allocation_status="COMPLETE" if not unalloc_objs else "PARTIAL",
                    heater_assignments=norm_heaters,
                    unallocated_guests=[
                        {
                            "id": g.id,
                            "name": g.name,
                            "reason": "Left unallocated under Pre-Event resource constraints.",
                        }
                        for g in unalloc_objs
                    ],
                )

        if cpsat_sol is None:
            cpsat_sol = solve_cpsat(
                initial_copy,
                time_limit_seconds=time_limit_seconds,
                mode=mode,
            )

        greedy_payload = serialize_phase2_solution(initial_copy, greedy_sol)
        cpsat_payload = serialize_phase2_solution(initial_copy, cpsat_sol)

        if not cpsat_payload["validation"]["all_passed"]:
            raise ValueError(
                f"Initial seating problem is not validly solvable (CP-SAT status: {cpsat_sol.status})."
            )

        # Record initial committed seating into previous_table for future dynamic events
        committed_problem = copy.deepcopy(initial_copy)
        for g in committed_problem.guests:
            if not g.cancelled and g.id in cpsat_sol.assignments:
                g.previous_table = cpsat_sol.assignments[g.id]
                g.is_new = False

        session_id = f"sess-{uuid.uuid4().hex[:10]}"
        session = SeatingSession(
            session_id=session_id,
            initial_problem=copy.deepcopy(committed_problem),
            initial_assignments=dict(cpsat_sol.assignments),
            problem=committed_problem,
            assignments=dict(cpsat_sol.assignments),
        )
        self._sessions[session_id] = session

        return session, {
            "session_id": session_id,
            "version": session.version,
            "problem": committed_problem.to_dict(),
            "assignments": {str(k): v for k, v in sorted(session.assignments.items())},
            "greedy": greedy_payload,
            "cpsat": cpsat_payload,
            "unresolved_events": [],
        }

    def reset_session(
        self,
        session_id: str,
        mode: str = "lexicographic",
        time_limit_seconds: float = 10.0,
        expected_version: Optional[int] = None,
    ) -> dict[str, Any]:
        """Restore a session cleanly to its initial valid committed arrangement."""
        with self._lock:
            session = self.get_session(session_id)
            if expected_version is not None and session.version != expected_version:
                raise SessionVersionConflictError(expected_version, session.version)
            session.problem = copy.deepcopy(session.initial_problem)
            session.assignments = dict(session.initial_assignments)
            session.applied_events.clear()
            session.event_history.clear()
            session.unresolved_events.clear()
            session.arrival_counter = 0
            session.version += 1

        # Recompute fresh baseline comparison metrics on initial state
        eval_problem = copy.deepcopy(session.problem)
        for g in eval_problem.guests:
            g.previous_table = None
        greedy_sol = solve_greedy(eval_problem)
        cpsat_sol = solve_cpsat(
            eval_problem, time_limit_seconds=time_limit_seconds, mode=mode
        )
        return {
            "session_id": session.session_id,
            "version": session.version,
            "problem": session.problem.to_dict(),
            "assignments": {str(k): v for k, v in sorted(session.assignments.items())},
            "greedy": serialize_phase2_solution(eval_problem, greedy_sol),
            "cpsat": serialize_phase2_solution(eval_problem, cpsat_sol),
            "unresolved_events": [],
        }

    def apply_event(
        self,
        session_id: str,
        event: ReallocationEvent,
        mode: str = "lexicographic",
        time_limit_seconds: float = 10.0,
        expected_version: Optional[int] = None,
    ) -> ReallocationResult:
        """Apply a dynamic event atomically with idempotency, optimistic concurrency, and rollback on validation failure."""
        with self._lock:
            return self._apply_event_locked(
                session_id=session_id,
                event=event,
                mode=mode,
                time_limit_seconds=time_limit_seconds,
                expected_version=expected_version,
            )

    def _apply_event_locked(
        self,
        *,
        session_id: str,
        event: ReallocationEvent,
        mode: str,
        time_limit_seconds: float,
        expected_version: Optional[int],
    ) -> ReallocationResult:
        session = self.get_session(session_id)

        # 1. Idempotency check: never apply the same committed event_id twice
        if event.event_id in session.applied_events:
            cached = session.applied_events[event.event_id]
            return ReallocationResult(
                session_id=session.session_id,
                version=int(cached.get("version", session.version)),
                event_id=event.event_id,
                event_type=event.event_type,
                committed=True,
                idempotent_replay=True,
                rolled_back=False,
                preserved_plan_valid_for_requested_change=True,
                message=f"Event '{event.event_id}' was already applied; skipped duplicate execution.",
                before_assignments=dict(cached["before_assignments"]),
                after_assignments=dict(cached["after_assignments"]),
                committed_problem=copy.deepcopy(session.problem),
                greedy=cached["greedy"],
                cpsat=cached["cpsat"],
                added_guest_ids=list(cached["added_guest_ids"]),
                relocated_guest_ids=list(cached["relocated_guest_ids"]),
                retained_guest_ids=list(cached["retained_guest_ids"]),
                before_relationship_score=int(cached.get("before_relationship_score", 0)),
                after_relationship_score=int(cached.get("after_relationship_score", 0)),
                unresolved_events=list(session.unresolved_events),
            )

        # 1b. Optimistic concurrency control check
        if expected_version is not None and session.version != expected_version:
            raise SessionVersionConflictError(expected_version, session.version)

        before_assignments = dict(session.assignments)
        _, before_breakdown = evaluate_solution(session.problem, before_assignments)
        before_rel_score = before_breakdown.relationship_score

        # 2. Copy-on-write candidate state (snapshot current valid seating into previous_table)
        candidate = copy.deepcopy(session.problem)
        for g in candidate.guests:
            if not g.cancelled and g.id in before_assignments:
                g.previous_table = before_assignments[g.id]
            g.is_new = False

        added_guest_ids: list[int] = []
        mutation_error: Optional[DiagnosticIssue] = None

        # 3. Apply requested event mutation to candidate copy ONLY
        etype = event.event_type
        payload = event.payload or {}

        if etype == "add_guests":
            raw_guests = payload.get("guests")
            existing_ids = {g.id for g in candidate.guests}
            new_guest_objs: list[Guest] = []

            if raw_guests is not None:
                seen_batch: set[int] = set()
                for rg in raw_guests:
                    g_obj = Guest.from_dict(rg)
                    if g_obj.id in existing_ids or g_obj.id in seen_batch:
                        mutation_error = DiagnosticIssue(
                            code="DUPLICATE_GUEST_ID",
                            message=f"Guest ID {g_obj.id} already exists in the seating plan.",
                            suggestion="Provide a unique guest ID or use a distinct event.",
                        )
                        break
                    seen_batch.add(g_obj.id)
                    g_obj.previous_table = None
                    g_obj.locked = False
                    g_obj.cancelled = False
                    g_obj.is_new = True
                    new_guest_objs.append(g_obj)
            else:
                count = int(payload.get("count", 1))
                seed = payload.get("seed")
                if seed is None:
                    session.arrival_counter += 1
                    seed = 1000 + session.arrival_counter * 37
                generated = create_unexpected_guests(
                    candidate.guests, count=count, seed=int(seed)
                )
                for g_obj in generated:
                    g_obj.previous_table = None
                    g_obj.is_new = True
                    new_guest_objs.append(g_obj)

            if mutation_error is None:
                candidate.guests.extend(new_guest_objs)
                added_guest_ids = [g.id for g in new_guest_objs]
                raw_rels = payload.get("relationships")
                if isinstance(raw_rels, list):
                    known_ids = {g.id for g in candidate.guests}
                    for rr in raw_rels:
                        edge = RelationshipEdge.from_dict(rr)
                        if (
                            edge.guest_a != edge.guest_b
                            and edge.guest_a in known_ids
                            and edge.guest_b in known_ids
                        ):
                            pair = edge.canonical_pair()
                            candidate.relationships = [
                                r for r in candidate.relationships if r.canonical_pair() != pair
                            ]
                            candidate.relationships.append(edge)

        elif etype == "cancel_guest":
            gid = int(payload["guest_id"])
            target = next((g for g in candidate.guests if g.id == gid), None)
            if target is None:
                mutation_error = DiagnosticIssue(
                    code="UNKNOWN_GUEST",
                    message=f"Guest ID {gid} was not found in the seating plan.",
                    suggestion="Select an existing active guest to cancel.",
                )
            elif target.cancelled:
                mutation_error = DiagnosticIssue(
                    code="ALREADY_CANCELLED",
                    message=f"Guest ID {gid} ({target.name}) is already cancelled.",
                    suggestion="No further action required.",
                )
            else:
                target.cancelled = True
                target.locked = False

        elif etype == "set_table_availability":
            tid = int(payload["table_id"])
            available = bool(payload["available"])
            table = next((t for t in candidate.tables if t.id == tid), None)
            if table is None:
                mutation_error = DiagnosticIssue(
                    code="UNKNOWN_TABLE",
                    message=f"Table {tid} was not found.",
                    suggestion="Choose an existing table ID.",
                )
            else:
                table.available = available

        elif etype == "add_table":
            t_data = dict(payload.get("table", payload))
            existing_tids = {t.id for t in candidate.tables}
            if "id" not in t_data or t_data["id"] is None:
                t_data["id"] = max(existing_tids, default=0) + 1
            new_table = Table.from_dict(t_data)
            if new_table.id in existing_tids:
                mutation_error = DiagnosticIssue(
                    code="DUPLICATE_TABLE_ID",
                    message=f"Table ID {new_table.id} already exists.",
                    suggestion="Use a unique table ID.",
                )
            else:
                candidate.tables.append(new_table)

        elif etype == "set_guest_lock":
            gid = int(payload["guest_id"])
            locked = bool(payload["locked"])
            target = next(
                (g for g in candidate.guests if g.id == gid and not g.cancelled),
                None,
            )
            if target is None:
                mutation_error = DiagnosticIssue(
                    code="UNKNOWN_ACTIVE_GUEST",
                    message=f"Active guest ID {gid} was not found.",
                    suggestion="Select an active seated guest to lock or unlock.",
                )
            else:
                target.locked = locked

        elif etype == "update_weights":
            candidate.weights = SolverWeights(
                family_split=int(payload.get("family_split", candidate.weights.family_split)),
                elderly_no_heater=int(
                    payload.get("elderly_no_heater", candidate.weights.elderly_no_heater)
                ),
                guest_movement=int(
                    payload.get("guest_movement", candidate.weights.guest_movement)
                ),
                vip_distance=int(payload.get("vip_distance", candidate.weights.vip_distance)),
                warm_preference=int(
                    payload.get("warm_preference", candidate.weights.warm_preference)
                ),
                relationship_scale=int(
                    payload.get("relationship_scale", candidate.weights.relationship_scale)
                ),
                social_group_split=int(
                    payload.get("social_group_split", candidate.weights.social_group_split)
                ),
                comfort_facility=int(
                    payload.get("comfort_facility", candidate.weights.comfort_facility)
                ),
                spatial_distance=int(
                    payload.get("spatial_distance", candidate.weights.spatial_distance)
                ),
            )
            if isinstance(payload.get("constraints"), dict):
                candidate.constraints = candidate.constraints.from_dict(
                    {**candidate.constraints.to_dict(), **payload["constraints"]}
                )

        elif etype == "upsert_relationship":
            rel_data = dict(payload.get("relationship", payload))
            edge = RelationshipEdge.from_dict(rel_data)
            known_ids = {g.id for g in candidate.guests}
            if edge.guest_a == edge.guest_b:
                mutation_error = DiagnosticIssue(
                    code="SELF_RELATIONSHIP",
                    message=f"Guest {edge.guest_a} cannot have a relationship edge with themselves.",
                    suggestion="Select two distinct guests.",
                )
            elif edge.guest_a not in known_ids or edge.guest_b not in known_ids:
                mutation_error = DiagnosticIssue(
                    code="UNKNOWN_GUEST",
                    message="One or both guests in the relationship do not exist in the seating plan.",
                    suggestion="Select existing guest IDs.",
                )
            else:
                pair = edge.canonical_pair()
                candidate.relationships = [
                    r for r in candidate.relationships if r.canonical_pair() != pair
                ]
                candidate.relationships.append(edge)

        elif etype == "remove_relationship":
            ga = int(payload["guest_a"])
            gb = int(payload["guest_b"])
            pair = (ga, gb) if ga <= gb else (gb, ga)
            candidate.relationships = [
                r for r in candidate.relationships if r.canonical_pair() != pair
            ]

        elif etype == "upsert_relationship_group":
            grp_data = dict(payload.get("group", payload))
            grp = RelationshipGroup.from_dict(grp_data)
            candidate.relationship_groups = [
                g for g in candidate.relationship_groups if g.id != grp.id
            ]
            candidate.relationship_groups.append(grp)

        elif etype == "remove_relationship_group":
            gid_str = str(payload["group_id"])
            candidate.relationship_groups = [
                g for g in candidate.relationship_groups if g.id != gid_str
            ]

        elif etype == "upsert_diplomacy_rule":
            rule_data = dict(payload.get("rule", payload))
            if not rule_data.get("id"):
                rule_data["id"] = f"dip-{uuid.uuid4().hex[:8]}"
            rule_type = str(rule_data.get("rule_type", "")).strip().lower()
            if rule_type not in DIPLOMACY_RULE_TYPES:
                mutation_error = DiagnosticIssue(
                    code="INVALID_DIPLOMACY_RULE_TYPE",
                    message=f"Unsupported diplomacy rule type '{rule_type}'.",
                    suggestion=f"Use one of: {', '.join(DIPLOMACY_RULE_TYPES)}.",
                )
            else:
                rule_obj = DiplomacyRule.from_dict(rule_data)
                candidate.diplomacy_rules = [
                    r for r in candidate.diplomacy_rules if r.id != rule_obj.id
                ]
                candidate.diplomacy_rules.append(rule_obj)

        elif etype == "remove_diplomacy_rule":
            rid = str(payload.get("rule_id") or payload.get("id") or "").strip()
            candidate.diplomacy_rules = [
                r for r in candidate.diplomacy_rules if r.id != rid
            ]

        elif etype == "update_table_facilities":
            tid = int(payload["table_id"])
            table = next((t for t in candidate.tables if t.id == tid), None)
            if table is None:
                mutation_error = DiagnosticIssue(
                    code="UNKNOWN_TABLE",
                    message=f"Table {tid} was not found.",
                    suggestion="Select an existing table ID.",
                )
            else:
                if "near_heater" in payload and payload["near_heater"] is not None:
                    nh = bool(payload["near_heater"])
                    table.near_heater = nh
                    if nh and "heater" not in table.facilities:
                        table.facilities.append("heater")
                    elif not nh:
                        table.facilities = [f for f in table.facilities if f != "heater"]
                if "draught_free" in payload and payload["draught_free"] is not None:
                    df = bool(payload["draught_free"])
                    table.draught_free = df
                    if df and "draught_free" not in table.facilities:
                        table.facilities.append("draught_free")
                    elif not df:
                        table.facilities = [f for f in table.facilities if f != "draught_free"]
                if "accessible" in payload and payload["accessible"] is not None:
                    table.accessible = bool(payload["accessible"])
                if "movable_heater_eligible" in payload and payload["movable_heater_eligible"] is not None:
                    table.movable_heater_eligible = bool(payload["movable_heater_eligible"])
                if isinstance(payload.get("facilities_remove"), list):
                    rem = {str(x).strip().lower() for x in payload["facilities_remove"]}
                    table.facilities = [f for f in table.facilities if f not in rem]
                    if "heater" in rem:
                        table.near_heater = False
                if isinstance(payload.get("facilities_add"), list):
                    for fac in payload["facilities_add"]:
                        fac_l = str(fac).strip().lower()
                        if fac_l and fac_l not in table.facilities:
                            table.facilities.append(fac_l)
                            if fac_l == "heater":
                                table.near_heater = True

        elif etype == "update_event_config":
            if "allocation_mode" in payload and payload["allocation_mode"] in ("best_possible", "strict"):
                candidate.event_config.allocation_mode = str(payload["allocation_mode"])
            if "available_movable_heaters" in payload and payload["available_movable_heaters"] is not None:
                candidate.event_config.available_movable_heaters = max(0, int(payload["available_movable_heaters"]))
            if "heater_tables_per_unit" in payload and payload["heater_tables_per_unit"] is not None:
                candidate.event_config.heater_tables_per_unit = max(1, int(payload["heater_tables_per_unit"]))

        elif etype == "set_must_sit_with":
            ga = int(payload["guest_a"])
            gb = int(payload["guest_b"])
            enabled = bool(payload.get("enabled", True))
            guest_a_obj = next((g for g in candidate.guests if g.id == ga and not g.cancelled), None)
            guest_b_obj = next((g for g in candidate.guests if g.id == gb and not g.cancelled), None)
            if guest_a_obj is None or guest_b_obj is None or ga == gb:
                mutation_error = DiagnosticIssue(
                    code="UNKNOWN_ACTIVE_GUEST",
                    message=f"Could not pair guests {ga} and {gb} (missing, cancelled, or identical).",
                    suggestion="Select two distinct active guests.",
                )
            else:
                if enabled:
                    if gb not in guest_a_obj.must_sit_with:
                        guest_a_obj.must_sit_with.append(gb)
                    if ga not in guest_b_obj.must_sit_with:
                        guest_b_obj.must_sit_with.append(ga)
                    # Clear conflicting separation tags between newly paired guests if requested
                    if payload.get("clear_conflicts", False):
                        guest_a_obj.conflicts = [c for c in guest_a_obj.conflicts if c != gb]
                        guest_b_obj.conflicts = [c for c in guest_b_obj.conflicts if c != ga]
                    # Also upsert a strong diplomacy edge if relationship_type provided
                    if payload.get("relationship_type"):
                        edge = RelationshipEdge(
                            guest_a=ga,
                            guest_b=gb,
                            relationship_type=str(payload["relationship_type"]),
                            weight=int(payload.get("weight", 12)),
                            group_id=str(payload["group_id"]) if payload.get("group_id") else None,
                        )
                        pair = edge.canonical_pair()
                        candidate.relationships = [
                            r for r in candidate.relationships if r.canonical_pair() != pair
                        ]
                        candidate.relationships.append(edge)
                else:
                    guest_a_obj.must_sit_with = [x for x in guest_a_obj.must_sit_with if x != gb]
                    guest_b_obj.must_sit_with = [x for x in guest_b_obj.must_sit_with if x != ga]

        elif etype == "reoptimise":
            pass

        else:
            mutation_error = DiagnosticIssue(
                code="UNSUPPORTED_EVENT",
                message=f"Unsupported event type: '{etype}'.",
                suggestion=(
                    "Use one of add_guests, cancel_guest, set_table_availability, "
                    "update_table_facilities, add_table, set_guest_lock, set_must_sit_with, "
                    "update_weights, upsert_relationship, remove_relationship, "
                    "upsert_relationship_group, remove_relationship_group, reoptimise."
                ),
            )

        if mutation_error is not None:
            unresolved_entry = {
                "event_id": event.event_id,
                "event_type": etype,
                "reason": mutation_error.message,
                "code": mutation_error.code,
                "suggestion": mutation_error.suggestion,
            }
            session.unresolved_events.append(unresolved_entry)
            return ReallocationResult(
                session_id=session.session_id,
                version=session.version,
                event_id=event.event_id,
                event_type=etype,
                committed=False,
                idempotent_replay=False,
                rolled_back=True,
                preserved_plan_valid_for_requested_change=False,
                message=f"Event rejected and rolled back: {mutation_error.message}",
                before_assignments=before_assignments,
                after_assignments=before_assignments,
                committed_problem=copy.deepcopy(session.problem),
                before_relationship_score=before_rel_score,
                after_relationship_score=before_rel_score,
                diagnostics=[mutation_error],
                unresolved_events=list(session.unresolved_events),
            )

        # Determine if this event altered heating or newly stranded elderly without heat
        before_table_map = session.problem.table_map()
        after_table_map = candidate.table_map()
        lost_elderly_heat = any(
            (g.elderly or g.grandparent)
            and g.id in before_assignments
            and (
                (before_assignments[g.id] in before_table_map and before_table_map[before_assignments[g.id]].near_heater)
                and (
                    before_assignments[g.id] not in after_table_map
                    or not after_table_map[before_assignments[g.id]].available
                    or not after_table_map[before_assignments[g.id]].near_heater
                )
            )
            for g in candidate.active_guests()
        )
        rescue_cold_elderly = bool(
            lost_elderly_heat
            or etype == "update_table_facilities"
            or (etype == "add_table" and bool(payload.get("near_heater")))
            or etype == "reoptimise"
        )

        # 4. Run BOTH state-aware Greedy and CP-SAT on identical candidate state
        greedy_sol = solve_greedy(candidate, rescue_cold_elderly=rescue_cold_elderly)
        cpsat_sol = solve_cpsat(
            candidate,
            time_limit_seconds=time_limit_seconds,
            mode=mode,
            rescue_cold_elderly=rescue_cold_elderly,
        )

        greedy_payload = serialize_phase2_solution(candidate, greedy_sol)
        cpsat_payload = serialize_phase2_solution(candidate, cpsat_sol)

        # 5. Atomic commit ONLY after independent validation succeeds AND solver reports feasible
        cpsat_valid = bool(cpsat_payload["validation"]["all_passed"]) and bool(cpsat_sol.feasible)
        if not cpsat_valid:
            diags = list(cpsat_sol.diagnostics)
            reason = (
                diags[0].message
                if diags
                else f"CP-SAT returned {cpsat_sol.status} and independent validation failed."
            )
            unresolved_entry = {
                "event_id": event.event_id,
                "event_type": etype,
                "cpsat_status": cpsat_sol.status,
                "reason": reason,
                "suggestion": diags[0].suggestion if diags else "Adjust venue constraints and retry.",
            }
            session.unresolved_events.append(unresolved_entry)
            session.event_history.append(
                {
                    "event_id": event.event_id,
                    "event_type": etype,
                    "committed": False,
                    "cpsat_status": cpsat_sol.status,
                }
            )
            return ReallocationResult(
                session_id=session.session_id,
                version=session.version,
                event_id=event.event_id,
                event_type=etype,
                committed=False,
                idempotent_replay=False,
                rolled_back=True,
                preserved_plan_valid_for_requested_change=False,
                message=(
                    f"Reallocation failed (CP-SAT: {cpsat_sol.status}). "
                    f"Last valid seating plan was preserved, but it does NOT reflect the requested '{etype}' change."
                ),
                before_assignments=before_assignments,
                after_assignments=before_assignments,
                committed_problem=copy.deepcopy(session.problem),
                greedy=greedy_payload,
                cpsat=cpsat_payload,
                added_guest_ids=added_guest_ids,
                before_relationship_score=before_rel_score,
                after_relationship_score=before_rel_score,
                diagnostics=diags,
                unresolved_events=list(session.unresolved_events),
            )

        # Validation succeeded -> Atomic swap & version increment!
        after_assignments = dict(cpsat_sol.assignments)
        relocated_ids: list[int] = []
        retained_ids: list[int] = []
        for g in candidate.active_guests():
            if g.previous_table is not None and g.id in after_assignments:
                if after_assignments[g.id] != g.previous_table:
                    relocated_ids.append(g.id)
                else:
                    retained_ids.append(g.id)

        session.problem = candidate
        session.assignments = after_assignments
        session.version += 1
        session.event_history.append(
            {
                "event_id": event.event_id,
                "event_type": etype,
                "version": session.version,
                "committed": True,
                "cpsat_status": cpsat_sol.status,
                "moved": len(relocated_ids),
                "retained": len(retained_ids),
            }
        )

        after_rel_score = cpsat_sol.breakdown.relationship_score
        # Cache committed result for idempotent replay
        session.applied_events[event.event_id] = {
            "version": session.version,
            "before_assignments": before_assignments,
            "after_assignments": after_assignments,
            "greedy": greedy_payload,
            "cpsat": cpsat_payload,
            "added_guest_ids": list(added_guest_ids),
            "relocated_guest_ids": list(relocated_ids),
            "retained_guest_ids": list(retained_ids),
            "before_relationship_score": before_rel_score,
            "after_relationship_score": after_rel_score,
        }

        return ReallocationResult(
            session_id=session.session_id,
            version=session.version,
            event_id=event.event_id,
            event_type=etype,
            committed=True,
            idempotent_replay=False,
            rolled_back=False,
            preserved_plan_valid_for_requested_change=True,
            message=(
                f"Event '{etype}' committed v{session.version} (CP-SAT: {cpsat_sol.status}). "
                f"Relocated: {len(relocated_ids)}, Retained: {len(retained_ids)}."
            ),
            before_assignments=before_assignments,
            after_assignments=after_assignments,
            committed_problem=copy.deepcopy(session.problem),
            greedy=greedy_payload,
            cpsat=cpsat_payload,
            added_guest_ids=added_guest_ids,
            relocated_guest_ids=relocated_ids,
            retained_guest_ids=retained_ids,
            before_relationship_score=before_rel_score,
            after_relationship_score=after_rel_score,
            unresolved_events=list(session.unresolved_events),
        )
