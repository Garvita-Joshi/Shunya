"""Core data models and JSON serialization for Shaadi Seating Solver."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .relationships import (
    DEFAULT_RELATIONSHIP_WEIGHTS,
    RelationshipEdge,
    RelationshipGroup,
    ResolvedRelationship,
    build_sparse_relationship_graph,
)


@dataclass
class SolverWeights:
    """Configurable penalty weights for soft constraints (lower total penalty is better)."""

    family_split: int = 100
    elderly_no_heater: int = 50
    guest_movement: int = 80
    vip_distance: int = 0
    warm_preference: int = 15
    relationship_scale: int = 1

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> "SolverWeights":
        if not data:
            return cls()
        return cls(
            family_split=int(data.get("family_split", 100)),
            elderly_no_heater=int(data.get("elderly_no_heater", 50)),
            guest_movement=int(data.get("guest_movement", 80)),
            vip_distance=int(data.get("vip_distance", 0)),
            warm_preference=int(data.get("warm_preference", 15)),
            relationship_scale=max(0, int(data.get("relationship_scale", 1))),
        )


@dataclass
class Guest:
    """Represents a single wedding guest and their seating requirements."""

    id: int
    name: str
    family_id: Optional[str] = None
    elderly: bool = False
    wheelchair: bool = False
    vip: bool = False
    conflicts: list[int] = field(default_factory=list)
    previous_table: Optional[int] = None
    locked: bool = False
    cancelled: bool = False
    is_new: bool = False
    grandparent: bool = False
    prefers_warm: bool = False
    space_required: int = 1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Guest":
        prev = (
            int(data["previous_table"])
            if data.get("previous_table") is not None
            else None
        )
        raw_space = data.get("space_required", 1)
        space_req = max(1, int(raw_space)) if raw_space is not None else 1
        return cls(
            id=int(data["id"]),
            name=str(data["name"]),
            family_id=data.get("family_id"),
            elderly=bool(data.get("elderly", False)),
            wheelchair=bool(data.get("wheelchair", False)),
            vip=bool(data.get("vip", False)),
            conflicts=[int(c) for c in data.get("conflicts", [])],
            previous_table=prev,
            locked=bool(data.get("locked", False)),
            cancelled=bool(data.get("cancelled", False)),
            is_new=bool(data.get("is_new", False)),
            grandparent=bool(data.get("grandparent", False)),
            prefers_warm=bool(data.get("prefers_warm", False)),
            space_required=space_req,
        )


@dataclass
class Table:
    """Represents a banquet table and its physical attributes."""

    id: int
    capacity: int
    near_heater: bool = False
    accessible: bool = False
    distance_from_stage: int = 1
    available: bool = True
    draught_free: bool = True
    wheelchair_spots: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Table":
        raw_wc_spots = data.get("wheelchair_spots")
        wc_spots = int(raw_wc_spots) if raw_wc_spots is not None else None
        return cls(
            id=int(data["id"]),
            capacity=int(data["capacity"]),
            near_heater=bool(data.get("near_heater", False)),
            accessible=bool(data.get("accessible", False)),
            distance_from_stage=int(data.get("distance_from_stage", 1)),
            available=bool(data.get("available", True)),
            draught_free=bool(data.get("draught_free", True)),
            wheelchair_spots=wc_spots,
        )


@dataclass
class SeatingProblem:
    """Complete input specification for a seating optimisation run."""

    guests: list[Guest]
    tables: list[Table]
    weights: SolverWeights = field(default_factory=SolverWeights)
    name: str = ""
    relationships: list[RelationshipEdge] = field(default_factory=list)
    relationship_groups: list[RelationshipGroup] = field(default_factory=list)
    relationship_type_weights: dict[str, int] = field(
        default_factory=lambda: dict(DEFAULT_RELATIONSHIP_WEIGHTS)
    )

    def active_guests(self) -> list[Guest]:
        """Return guests who are currently attending (not cancelled)."""
        return [g for g in self.guests if not g.cancelled]

    def cancelled_guests(self) -> list[Guest]:
        """Return guests marked as cancelled."""
        return [g for g in self.guests if g.cancelled]

    def guest_map(self) -> dict[int, Guest]:
        return {g.id: g for g in self.guests}

    def active_guest_map(self) -> dict[int, Guest]:
        return {g.id: g for g in self.active_guests()}

    def table_map(self) -> dict[int, Table]:
        return {t.id: t for t in self.tables}

    def available_tables(self) -> list[Table]:
        return [t for t in self.tables if t.available]

    def resolved_relationship_graph(
        self,
    ) -> tuple[list[ResolvedRelationship], dict[int, dict[int, ResolvedRelationship]], set[tuple[int, int]]]:
        """Return (resolved_edges, adjacency_map, graph_hard_conflicts) for active guests."""
        if not self.relationships and not self.relationship_groups:
            return [], {}, set()
        return build_sparse_relationship_graph(
            active_guest_map=self.active_guest_map(),
            relationships=self.relationships,
            relationship_groups=self.relationship_groups,
            family_split_weight=self.weights.family_split,
            relationship_type_weights=self.relationship_type_weights,
        )

    def symmetric_conflicts(self) -> set[tuple[int, int]]:
        """Return deduplicated unordered pairs (min_id, max_id) of conflicting active guests.

        Includes both legacy Guest.conflicts lists and Social Graph `strict_conflict` edges.
        """
        active = self.active_guests()
        valid_ids = {g.id for g in active}
        pairs: set[tuple[int, int]] = set()
        for g in active:
            for other_id in g.conflicts:
                if other_id != g.id and other_id in valid_ids:
                    a, b = (g.id, other_id) if g.id < other_id else (other_id, g.id)
                    pairs.add((a, b))
        if self.relationships or self.relationship_groups:
            _, _, graph_conflicts = self.resolved_relationship_graph()
            pairs |= graph_conflicts
        return pairs

    def families(self) -> dict[str, list[int]]:
        """Return mapping of family_id -> active member guest IDs for families with >= 2 active members."""
        grouped: dict[str, list[int]] = {}
        for g in self.active_guests():
            if g.family_id:
                grouped.setdefault(g.family_id, []).append(g.id)
        return {fid: members for fid, members in grouped.items() if len(members) >= 2}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SeatingProblem":
        raw_type_weights = data.get("relationship_type_weights")
        merged_type_weights = dict(DEFAULT_RELATIONSHIP_WEIGHTS)
        if isinstance(raw_type_weights, dict):
            for k, v in raw_type_weights.items():
                if k in merged_type_weights and v is not None:
                    merged_type_weights[str(k)] = int(v)
        return cls(
            name=str(data.get("name", "")),
            weights=SolverWeights.from_dict(data.get("weights")),
            guests=[Guest.from_dict(g) for g in data.get("guests", [])],
            tables=[Table.from_dict(t) for t in data.get("tables", [])],
            relationships=[
                RelationshipEdge.from_dict(r) for r in data.get("relationships", [])
            ],
            relationship_groups=[
                RelationshipGroup.from_dict(rg)
                for rg in data.get("relationship_groups", [])
            ],
            relationship_type_weights=merged_type_weights,
        )

    @classmethod
    def from_json_file(cls, path: str | Path) -> "SeatingProblem":
        with Path(path).open("r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "weights": asdict(self.weights),
            "guests": [asdict(g) for g in self.guests],
            "tables": [asdict(t) for t in self.tables],
        }
        if self.relationships:
            out["relationships"] = [r.to_dict() for r in self.relationships]
        if self.relationship_groups:
            out["relationship_groups"] = [rg.to_dict() for rg in self.relationship_groups]
        if self.relationship_type_weights != DEFAULT_RELATIONSHIP_WEIGHTS:
            out["relationship_type_weights"] = dict(self.relationship_type_weights)
        return out


@dataclass
class DiagnosticIssue:
    """Actionable error or infeasibility explanation."""

    code: str
    message: str
    suggestion: str


@dataclass
class ScoreBreakdown:
    """Exact soft-constraint metrics and weighted penalties for a solution."""

    total_penalty: int
    family_splits: int
    family_split_penalty: int
    elderly_without_heater: int
    elderly_penalty: int
    guests_moved: int
    movement_penalty: int
    vip_distance_sum: int
    vip_penalty: int
    guests_retained: int = 0
    warm_pref_unmet: int = 0
    warm_pref_penalty: int = 0
    relationship_penalty: int = 0
    relationship_score: int = 0
    positive_relationships_satisfied: int = 0
    positive_relationships_total: int = 0
    negative_relationships_avoided: int = 0
    negative_relationships_violated: int = 0
    negative_relationships_total: int = 0
    strict_conflicts_respected: int = 0
    strict_conflicts_total: int = 0


@dataclass
class SeatingSolution:
    """Unified result format returned by both Greedy and CP-SAT solvers."""

    solver_name: str
    status: str
    feasible: bool
    assignments: dict[int, int]  # guest_id -> table_id
    solve_time_ms: float
    breakdown: Optional[ScoreBreakdown] = None
    diagnostics: list[DiagnosticIssue] = field(default_factory=list)
    hard_violations: list[str] = field(default_factory=list)
    objective_value: Optional[float] = None
    objective_bound: Optional[float] = None
    optimality_gap: Optional[float] = None
    optimisation_mode: str = "weighted"
    movement_stage_status: Optional[str] = None
    proven_minimum_movement: bool = False
    num_variables: Optional[int] = None
    num_constraints: Optional[int] = None

    def tables_to_guests(self) -> dict[int, list[int]]:
        """Group assigned guest IDs by table ID."""
        by_table: dict[int, list[int]] = {}
        for guest_id, table_id in sorted(self.assignments.items()):
            by_table.setdefault(table_id, []).append(guest_id)
        return by_table

    def to_dict(self) -> dict[str, Any]:
        return {
            "solver_name": self.solver_name,
            "status": self.status,
            "feasible": self.feasible,
            "assignments": {str(k): v for k, v in sorted(self.assignments.items())},
            "solve_time_ms": round(self.solve_time_ms, 3),
            "breakdown": asdict(self.breakdown) if self.breakdown else None,
            "diagnostics": [asdict(d) for d in self.diagnostics],
            "hard_violations": list(self.hard_violations),
            "objective_value": self.objective_value,
            "objective_bound": self.objective_bound,
            "optimality_gap": (
                round(self.optimality_gap, 6)
                if self.optimality_gap is not None
                else None
            ),
            "optimisation_mode": self.optimisation_mode,
            "movement_stage_status": self.movement_stage_status,
            "proven_minimum_movement": self.proven_minimum_movement,
            "num_variables": self.num_variables,
            "num_constraints": self.num_constraints,
        }
