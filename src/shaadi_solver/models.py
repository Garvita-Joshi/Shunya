"""Core data models and JSON serialization for Shunya Seating Platform."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .constraints import ConstraintConfig, EventConfig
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
    social_group_split: int = 60
    comfort_facility: int = 25
    spatial_distance: int = 0
    grandparent_comfort_miss: int = 85
    draught_preference: int = 20
    heater_unit_cost: int = 5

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
            social_group_split=max(0, int(data.get("social_group_split", 60))),
            comfort_facility=max(0, int(data.get("comfort_facility", 25))),
            spatial_distance=max(0, int(data.get("spatial_distance", 0))),
            grandparent_comfort_miss=max(0, int(data.get("grandparent_comfort_miss", 85))),
            draught_preference=max(0, int(data.get("draught_preference", 20))),
            heater_unit_cost=max(0, int(data.get("heater_unit_cost", 5))),
        )


@dataclass
class Guest:
    """Represents a single guest and their multi-dimensional seating requirements."""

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
    # Generalised platform attributes (backward-compatible defaults)
    social_groups: list[str] = field(default_factory=list)
    age_category: Optional[str] = None
    accessibility_needs: list[str] = field(default_factory=list)
    comfort_preferences: list[str] = field(default_factory=list)
    vip_priority: int = 0
    must_sit_with: list[int] = field(default_factory=list)
    arrival_status: str = "confirmed"
    mandatory_requirements: list[str] = field(default_factory=list)
    custom_requirements: dict[str, Any] = field(default_factory=dict)

    def needs_warmth(self) -> bool:
        return bool(
            self.elderly
            or self.grandparent
            or self.prefers_warm
            or "medical_warmth" in self.mandatory_requirements
            or "heater" in self.mandatory_requirements
        )

    def has_mandatory_warmth(self, cfg: ConstraintConfig) -> bool:
        if "medical_warmth" in self.mandatory_requirements or "heater" in self.mandatory_requirements:
            return True
        return bool(cfg.grandparent_comfort and self.grandparent)

    def has_mandatory_draught_free(self, cfg: ConstraintConfig) -> bool:
        if "draught_free" in self.mandatory_requirements or "medical_draught_free" in self.mandatory_requirements:
            return True
        return bool(cfg.grandparent_comfort and self.grandparent)

    @property
    def draught_sensitive(self) -> bool:
        return bool(self.grandparent or "draught_free" in self.comfort_preferences or "draught_free" in self.mandatory_requirements)

    def __post_init__(self) -> None:
        # Synchronize multi-attribute lists seamlessly with legacy boolean flags
        self.social_groups = [str(g).strip() for g in self.social_groups if str(g).strip()]
        self.mandatory_requirements = [
            str(m).strip().lower() for m in self.mandatory_requirements if str(m).strip()
        ]
        self.accessibility_needs = [
            str(a).strip().lower() for a in self.accessibility_needs if str(a).strip()
        ]
        if self.wheelchair and "wheelchair" not in self.accessibility_needs:
            self.accessibility_needs.append("wheelchair")
        elif "wheelchair" in self.accessibility_needs:
            self.wheelchair = True

        self.comfort_preferences = [
            str(c).strip().lower() for c in self.comfort_preferences if str(c).strip()
        ]
        if self.prefers_warm and "heater" not in self.comfort_preferences:
            self.comfort_preferences.append("heater")
        elif "heater" in self.comfort_preferences:
            self.prefers_warm = True

        self.vip_priority = max(0, int(self.vip_priority or 0))
        if self.vip and self.vip_priority == 0:
            self.vip_priority = 1
        elif self.vip_priority > 0:
            self.vip = True

        if self.cancelled:
            self.arrival_status = "cancelled"
        elif self.arrival_status == "cancelled":
            self.cancelled = True
        elif self.is_new and self.arrival_status == "confirmed":
            self.arrival_status = "unexpected"
        elif self.arrival_status == "unexpected":
            self.is_new = True

        self.must_sit_with = sorted({int(m) for m in self.must_sit_with if int(m) != int(self.id)})
        self.conflicts = [int(c) for c in self.conflicts]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Guest":
        prev = (
            int(data["previous_table"])
            if data.get("previous_table") is not None
            else None
        )
        raw_space = data.get("space_required", 1)
        space_req = max(1, int(raw_space)) if raw_space is not None else 1
        raw_age = data.get("age_category")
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
            social_groups=[
                str(s).strip() for s in (data.get("social_groups") or []) if str(s).strip()
            ],
            age_category=str(raw_age).strip().lower() if raw_age else None,
            accessibility_needs=[
                str(a).strip().lower()
                for a in (data.get("accessibility_needs") or [])
                if str(a).strip()
            ],
            comfort_preferences=[
                str(c).strip().lower()
                for c in (data.get("comfort_preferences") or [])
                if str(c).strip()
            ],
            vip_priority=int(data.get("vip_priority", 0) or 0),
            must_sit_with=[int(m) for m in (data.get("must_sit_with") or [])],
            arrival_status=str(data.get("arrival_status", "confirmed")).strip().lower(),
            mandatory_requirements=[
                str(m).strip().lower()
                for m in (data.get("mandatory_requirements") or [])
                if str(m).strip()
            ],
            custom_requirements=dict(data.get("custom_requirements") or {}),
        )


@dataclass
class Table:
    """Represents a banquet/venue table and its physical, spatial & facility attributes."""

    id: int
    capacity: int
    near_heater: bool = False
    accessible: bool = False
    distance_from_stage: int = 1
    available: bool = True
    draught_free: bool = True
    wheelchair_spots: Optional[int] = None
    movable_heater_eligible: bool = True
    # Generalised venue attributes
    name: Optional[str] = None
    reserved_seats: int = 0
    facilities: list[str] = field(default_factory=list)
    zone: Optional[str] = None
    x: Optional[float] = None
    y: Optional[float] = None
    landmark_distances: dict[str, float] = field(default_factory=dict)
    custom_attributes: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.reserved_seats = max(0, int(self.reserved_seats or 0))
        self.facilities = [str(f).strip().lower() for f in self.facilities if str(f).strip()]
        if self.near_heater and "heater" not in self.facilities:
            self.facilities.append("heater")
        elif "heater" in self.facilities:
            self.near_heater = True
        if self.draught_free and "draught_free" not in self.facilities:
            self.facilities.append("draught_free")

    def effective_capacity(self, enforce_reserved: bool = True) -> int:
        if enforce_reserved and self.reserved_seats > 0:
            return max(0, self.capacity - self.reserved_seats)
        return max(0, self.capacity)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Table":
        raw_wc_spots = data.get("wheelchair_spots")
        wc_spots = int(raw_wc_spots) if raw_wc_spots is not None else None
        raw_x = data.get("x")
        raw_y = data.get("y")
        raw_lm = data.get("landmark_distances")
        return cls(
            id=int(data["id"]),
            capacity=int(data["capacity"]),
            near_heater=bool(data.get("near_heater", False)),
            accessible=bool(data.get("accessible", False)),
            distance_from_stage=int(data.get("distance_from_stage", 1)),
            available=bool(data.get("available", True)),
            draught_free=bool(data.get("draught_free", True)),
            wheelchair_spots=wc_spots,
            movable_heater_eligible=bool(data.get("movable_heater_eligible", True)),
            name=str(data["name"]).strip() if data.get("name") else None,
            reserved_seats=max(0, int(data.get("reserved_seats", 0) or 0)),
            facilities=[
                str(f).strip().lower() for f in (data.get("facilities") or []) if str(f).strip()
            ],
            zone=str(data["zone"]).strip() if data.get("zone") else None,
            x=float(raw_x) if raw_x is not None else None,
            y=float(raw_y) if raw_y is not None else None,
            landmark_distances={
                str(k): float(v) for k, v in raw_lm.items()
            } if isinstance(raw_lm, dict) else {},
            custom_attributes=dict(data.get("custom_attributes") or {}),
        )


DIPLOMACY_RULE_TYPES: tuple[str, ...] = (
    "must_sit_together",
    "must_stay_separate",
    "prefer_proximity",
    "keep_distance",
    "vip_protocol",
)

DIPLOMACY_RULE_METADATA: dict[str, dict[str, Any]] = {
    "must_sit_together": {
        "label": "Must Sit Together",
        "description": "Two families, groups, or selected guests (e.g. businessmen, maternal family) sit at the same table.",
        "default_enforcement": "hard",
        "default_weight": 180,
        "needs_target": False,
    },
    "must_stay_separate": {
        "label": "Must Stay Separate",
        "description": "Two guests or groups (e.g. disputed relatives or rival families) never share a table.",
        "default_enforcement": "hard",
        "default_weight": 200,
        "needs_target": True,
    },
    "prefer_proximity": {
        "label": "Prefer Proximity",
        "description": "Two families or groups sit in the same venue zone / nearby tables (not necessarily the same table).",
        "default_enforcement": "soft",
        "default_weight": 90,
        "needs_target": True,
    },
    "keep_distance": {
        "label": "Keep Distance",
        "description": "Two sensitive groups are seated away from each other in different venue zones.",
        "default_enforcement": "soft",
        "default_weight": 150,
        "needs_target": True,
    },
    "vip_protocol": {
        "label": "VIP / Protocol Priority",
        "description": "Prioritise dignitaries or senior VIPs at front tables, specific venue zones, or a pinned table.",
        "default_enforcement": "soft",
        "default_weight": 120,
        "needs_target": False,
    },
}


@dataclass
class DiplomacyRule:
    """Sparse, opt-in diplomacy rule targeting specific guests, families, or social tags."""

    id: str
    rule_type: str
    label: str = ""
    enforcement: str = "soft"  # "hard" | "soft"
    weight: int = 120
    source_family_id: Optional[str] = None
    source_group: Optional[str] = None
    source_guest_ids: list[int] = field(default_factory=list)
    target_family_id: Optional[str] = None
    target_group: Optional[str] = None
    target_guest_ids: list[int] = field(default_factory=list)
    target_zones: list[str] = field(default_factory=list)
    pinned_table_id: Optional[int] = None
    enabled: bool = True

    def __post_init__(self) -> None:
        self.rule_type = str(self.rule_type or "").strip().lower()
        if self.rule_type not in DIPLOMACY_RULE_TYPES:
            raise ValueError(
                f"Unsupported diplomacy rule_type '{self.rule_type}'. Expected one of {DIPLOMACY_RULE_TYPES}."
            )
        self.enforcement = str(self.enforcement or "soft").strip().lower()
        if self.enforcement not in ("hard", "soft"):
            self.enforcement = "soft"
        self.weight = max(0, int(self.weight if self.weight is not None else 120))
        self.source_family_id = (str(self.source_family_id).strip() or None) if self.source_family_id else None
        self.source_group = (str(self.source_group).strip() or None) if self.source_group else None
        self.source_guest_ids = sorted({int(g) for g in (self.source_guest_ids or [])})
        self.target_family_id = (str(self.target_family_id).strip() or None) if self.target_family_id else None
        self.target_group = (str(self.target_group).strip() or None) if self.target_group else None
        self.target_guest_ids = sorted({int(g) for g in (self.target_guest_ids or [])})
        self.target_zones = [str(z).strip() for z in (self.target_zones or []) if str(z).strip()]
        self.pinned_table_id = int(self.pinned_table_id) if self.pinned_table_id is not None else None
        self.enabled = bool(self.enabled)
        if not self.label:
            self.label = DIPLOMACY_RULE_METADATA[self.rule_type]["label"]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DiplomacyRule":
        rtype = str(data.get("rule_type", "")).strip().lower()
        meta = DIPLOMACY_RULE_METADATA.get(rtype, {})
        raw_pinned = data.get("pinned_table_id")
        return cls(
            id=str(data.get("id") or f"dip-{rtype}-{abs(hash(str(data))) % 100000}"),
            rule_type=rtype,
            label=str(data.get("label") or ""),
            enforcement=str(data.get("enforcement") or meta.get("default_enforcement", "soft")),
            weight=int(data.get("weight", meta.get("default_weight", 120))),
            source_family_id=data.get("source_family_id"),
            source_group=data.get("source_group"),
            source_guest_ids=[int(g) for g in (data.get("source_guest_ids") or [])],
            target_family_id=data.get("target_family_id"),
            target_group=data.get("target_group"),
            target_guest_ids=[int(g) for g in (data.get("target_guest_ids") or [])],
            target_zones=[str(z) for z in (data.get("target_zones") or []) if str(z).strip()],
            pinned_table_id=int(raw_pinned) if raw_pinned not in (None, "") else None,
            enabled=bool(data.get("enabled", True)),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SeatingProblem:
    """Complete input specification for a generalised seating optimisation run."""

    guests: list[Guest]
    tables: list[Table]
    weights: SolverWeights = field(default_factory=SolverWeights)
    name: str = ""
    relationships: list[RelationshipEdge] = field(default_factory=list)
    relationship_groups: list[RelationshipGroup] = field(default_factory=list)
    relationship_type_weights: dict[str, int] = field(
        default_factory=lambda: dict(DEFAULT_RELATIONSHIP_WEIGHTS)
    )
    event_config: EventConfig = field(default_factory=EventConfig)
    constraints: ConstraintConfig = field(default_factory=ConstraintConfig)
    diplomacy_rules: list[DiplomacyRule] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.name and (
            not self.event_config.event_name
            or self.event_config.event_name == "Untitled Seating Event"
        ):
            self.event_config.event_name = self.name
        elif self.event_config.event_name and not self.name:
            self.name = self.event_config.event_name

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

    def effective_table_capacity(self, table: Table) -> int:
        return table.effective_capacity(enforce_reserved=self.constraints.reserved_seats)

    def resolved_relationship_graph(
        self,
    ) -> tuple[list[ResolvedRelationship], dict[int, dict[int, ResolvedRelationship]], set[tuple[int, int]]]:
        """Return (resolved_edges, adjacency_map, graph_hard_conflicts) for active guests."""
        if not self.relationships and not self.relationship_groups:
            return [], {}, set()
        fam_weight = (
            self.weights.family_split if self.constraints.family_grouping else 0
        )
        return build_sparse_relationship_graph(
            active_guest_map=self.active_guest_map(),
            relationships=self.relationships,
            relationship_groups=self.relationship_groups,
            family_split_weight=fam_weight,
            relationship_type_weights=self.relationship_type_weights,
        )

    def symmetric_conflicts(self) -> set[tuple[int, int]]:
        """Return deduplicated unordered pairs (min_id, max_id) of conflicting active guests."""
        if not self.constraints.mandatory_separation:
            return set()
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

    def mandatory_grouping_pairs(self) -> set[tuple[int, int]]:
        """Return deduplicated unordered pairs (min_id, max_id) linked via Guest.must_sit_with."""
        if not self.constraints.mandatory_grouping:
            return set()
        active = self.active_guests()
        valid_ids = {g.id for g in active}
        pairs: set[tuple[int, int]] = set()
        for g in active:
            for other_id in g.must_sit_with:
                if other_id != g.id and other_id in valid_ids:
                    a, b = (g.id, other_id) if g.id < other_id else (other_id, g.id)
                    pairs.add((a, b))
        return pairs

    def mandatory_grouping_components(self) -> list[list[int]]:
        """Return connected components of active guests required to sit at the exact same table."""
        pairs = self.mandatory_grouping_pairs()
        if not pairs:
            return []
        adj: dict[int, set[int]] = {}
        for a, b in pairs:
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
        visited: set[int] = set()
        components: list[list[int]] = []
        for start in sorted(adj.keys()):
            if start in visited:
                continue
            comp: list[int] = []
            stack = [start]
            visited.add(start)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for nxt in sorted(adj[cur]):
                    if nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
            components.append(sorted(comp))
        return components

    def families(self) -> dict[str, list[int]]:
        """Return mapping of family_id -> active member guest IDs for families with >= 2 active members."""
        grouped: dict[str, list[int]] = {}
        for g in self.active_guests():
            if g.family_id:
                grouped.setdefault(g.family_id, []).append(g.id)
        return {fid: members for fid, members in grouped.items() if len(members) >= 2}

    def social_groups_map(self) -> dict[str, list[int]]:
        """Return mapping of social_group_tag -> active member guest IDs for overlapping groups (>= 2)."""
        grouped: dict[str, list[int]] = {}
        for g in self.active_guests():
            for tag in g.social_groups:
                grouped.setdefault(tag, []).append(g.id)
        return {tag: sorted(set(members)) for tag, members in grouped.items() if len(set(members)) >= 2}

    def active_diplomacy_rules(self) -> list[DiplomacyRule]:
        """Return enabled diplomacy rules configured for this seating problem."""
        return [r for r in self.diplomacy_rules if r.enabled]

    def resolve_diplomacy_selector(
        self,
        family_id: Optional[str] = None,
        group: Optional[str] = None,
        guest_ids: Optional[list[int]] = None,
    ) -> list[int]:
        """Resolve an optional family_id / social_group / guest_ids selector into active guest IDs."""
        active = self.active_guests()
        active_ids = {g.id for g in active}
        matched: set[int] = set()
        if guest_ids:
            for gid in guest_ids:
                if int(gid) in active_ids:
                    matched.add(int(gid))
        if family_id:
            fid_norm = family_id.strip().lower()
            for g in active:
                if g.family_id and g.family_id.strip().lower() == fid_norm:
                    matched.add(g.id)
        if group:
            grp_norm = group.strip().lower()
            for g in active:
                if any(sg.strip().lower() == grp_norm for sg in g.social_groups):
                    matched.add(g.id)
        return sorted(matched)

    def venue_zone_buckets(self) -> dict[int, str]:
        """Map each available table ID to its canonical venue zone key.

        Uses normalized Table.zone when >= 2 distinct zones exist across available tables;
        otherwise falls back to stage-distance rows ('row_<distance_from_stage>') so
        proximity and keep-distance rules work even on venues without explicit zone labels.
        """
        avail = self.available_tables()
        raw_zones = {
            (t.zone or "").strip().lower()
            for t in avail
            if (t.zone or "").strip()
        }
        if len(raw_zones) >= 2:
            return {t.id: ((t.zone or "general").strip().lower() or "general") for t in avail}
        return {t.id: f"row_{t.distance_from_stage}" for t in avail}

    def guest_bride_groom_proximity_map(self) -> dict[int, int]:
        """Compute non-negative proximity score to Bride & Groom for every active guest."""
        active = self.active_guests()
        _, rel_adj, _ = self.resolved_relationship_graph()
        immediate_tokens = ("bride", "groom", "dulhan", "dulha", "immediate", "couple", "f01")
        extended_tokens = ("family", "maternal", "paternal", "relative", "vip")
        scores: dict[int, int] = {}
        for g in active:
            explicit = g.custom_requirements.get("bride_groom_proximity")
            if explicit is None:
                explicit = g.custom_requirements.get("couple_proximity")
            if explicit is not None:
                try:
                    scores[g.id] = max(0, min(400, int(explicit)))
                    continue
                except (TypeError, ValueError):
                    pass

            score = 0
            eff_vip = g.vip_priority if g.vip_priority > 0 else (1 if g.vip else 0)
            score += eff_vip * 15
            if g.grandparent:
                score += 12
            if g.elderly:
                score += 2
            fid_low = (g.family_id or "").strip().lower()
            tags_low = " ".join(sg.strip().lower() for sg in g.social_groups)
            combined_text = f"{fid_low} {tags_low} {g.name.lower()}"
            if any(tok in combined_text for tok in immediate_tokens):
                score += 25
            elif any(tok in combined_text for tok in extended_tokens):
                score += 8
            if g.id in rel_adj:
                pos_sum = sum(
                    max(0, rel.effective_objective_weight)
                    for rel in rel_adj[g.id].values()
                    if not rel.is_hard_conflict
                )
                score += min(40, pos_sum)
            scores[g.id] = min(400, score)
        return scores

    def guest_family_proximity_map(self) -> dict[int, int]:
        """Compute non-negative family cohesion/proximity priority for scarce-seat tie-breaking."""
        active = self.active_guests()
        fams = self.families()
        _, rel_adj, _ = self.resolved_relationship_graph()
        bg_map = self.guest_bride_groom_proximity_map()
        scores: dict[int, int] = {}
        for g in active:
            explicit = g.custom_requirements.get("family_proximity")
            if explicit is not None:
                try:
                    scores[g.id] = max(0, min(400, int(explicit)))
                    continue
                except (TypeError, ValueError):
                    pass

            score = 0
            if g.family_id:
                fam_size = len(fams.get(g.family_id, [g.id]))
                score += fam_size * 15
            if g.must_sit_with:
                score += 12
            if g.social_groups:
                score += min(24, len(g.social_groups) * 6)
            if g.id in rel_adj:
                pos_sum = sum(
                    max(0, rel.effective_objective_weight)
                    for rel in rel_adj[g.id].values()
                    if not rel.is_hard_conflict
                )
                score += min(50, pos_sum)
            score += bg_map.get(g.id, 0) // 3
            scores[g.id] = min(400, score)
        return scores

    def known_elderly_pairs(self) -> list[tuple[int, int]]:
        """Return deduplicated pairs (a < b) of elderly/grandparent guests who already know each other."""
        elderly_guests = [g for g in self.active_guests() if g.elderly or g.grandparent]
        if len(elderly_guests) < 2:
            return []
        eld_ids = {g.id for g in elderly_guests}
        pairs: set[tuple[int, int]] = set()

        by_family: dict[str, list[int]] = {}
        by_group: dict[str, list[int]] = {}
        for g in elderly_guests:
            if g.family_id:
                by_family.setdefault(g.family_id, []).append(g.id)
            for sg in g.social_groups:
                by_group.setdefault(sg.strip().lower(), []).append(g.id)
            for mid in g.must_sit_with:
                if mid in eld_ids and mid != g.id:
                    pairs.add((min(g.id, mid), max(g.id, mid)))

        for members in list(by_family.values()) + list(by_group.values()):
            if len(members) >= 2:
                sm = sorted(set(members))
                for i in range(len(sm)):
                    for j in range(i + 1, len(sm)):
                        pairs.add((sm[i], sm[j]))

        resolved_rels, _, _ = self.resolved_relationship_graph()
        for rel in resolved_rels:
            if not rel.is_hard_conflict and rel.effective_objective_weight > 0:
                a, b = rel.guest_a, rel.guest_b
                if a in eld_ids and b in eld_ids and a != b:
                    pairs.add((min(a, b), max(a, b)))

        # Avoid overlapping with hard conflict pairs
        conflict_set = set(self.symmetric_conflicts())
        return sorted(p for p in pairs if p not in conflict_set)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SeatingProblem":
        raw_type_weights = data.get("relationship_type_weights")
        merged_type_weights = dict(DEFAULT_RELATIONSHIP_WEIGHTS)
        if isinstance(raw_type_weights, dict):
            for k, v in raw_type_weights.items():
                if k in merged_type_weights and v is not None:
                    merged_type_weights[str(k)] = int(v)
        name_val = str(data.get("name", ""))
        return cls(
            name=name_val,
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
            event_config=EventConfig.from_dict(data.get("event_config"), fallback_name=name_val),
            constraints=ConstraintConfig.from_dict(data.get("constraints")),
            diplomacy_rules=[
                DiplomacyRule.from_dict(dr) for dr in (data.get("diplomacy_rules") or [])
            ],
        )

    @classmethod
    def from_json_file(cls, path: str | Path) -> "SeatingProblem":
        with Path(path).open("r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "event_config": self.event_config.to_dict(),
            "constraints": self.constraints.to_dict(),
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
        if self.diplomacy_rules:
            out["diplomacy_rules"] = [r.to_dict() for r in self.diplomacy_rules]
        return out


@dataclass
class DiagnosticIssue:
    """Actionable error, warning, or infeasibility explanation."""

    code: str
    message: str
    suggestion: str
    severity: str = "error"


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
    social_group_splits: int = 0
    social_group_split_penalty: int = 0
    comfort_unmet: int = 0
    comfort_penalty: int = 0
    reserved_seats_total: int = 0
    mandatory_groups_count: int = 0
    diplomacy_unmet: int = 0
    diplomacy_penalty: int = 0
    diplomacy_rules_satisfied: int = 0
    diplomacy_rules_total: int = 0
    grandparents_without_warm: int = 0
    draught_unmet: int = 0
    unallocated_count: int = 0
    wheelchair_unallocated: int = 0
    elderly_warm_requested: int = 0
    elderly_warm_satisfied: int = 0
    elderly_warm_unmet: int = 0
    movable_heaters_used: int = 0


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
    warnings: list[DiagnosticIssue] = field(default_factory=list)
    hard_violations: list[str] = field(default_factory=list)
    objective_value: Optional[float] = None
    objective_bound: Optional[float] = None
    optimality_gap: Optional[float] = None
    optimisation_mode: str = "weighted"
    allocation_mode: str = "best_possible"
    allocation_status: str = "COMPLETE"
    heater_assignments: list[int] = field(default_factory=list)
    unallocated_guests: list[dict[str, Any]] = field(default_factory=list)
    resource_summary: dict[str, Any] = field(default_factory=dict)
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
            "allocation_status": self.allocation_status,
            "allocation_mode": self.allocation_mode,
            "assignments": {str(k): v for k, v in sorted(self.assignments.items())},
            "heater_assignments": list(self.heater_assignments),
            "unallocated_guests": list(self.unallocated_guests),
            "unallocated_guest_ids": [
                u["guest_id"]
                for u in self.unallocated_guests
                if isinstance(u, dict) and "guest_id" in u
            ],
            "resource_summary": dict(self.resource_summary),
            "solve_time_ms": round(self.solve_time_ms, 3),
            "breakdown": asdict(self.breakdown) if self.breakdown else None,
            "diagnostics": [asdict(d) for d in self.diagnostics],
            "warnings": [asdict(w) for w in self.warnings],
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
