"""Sparse weighted Social Relationship Graph model and deduplication rules for Shunya."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

RELATIONSHIP_TYPES: tuple[str, ...] = (
    "immediate_family",
    "close_friends",
    "extended_family",
    "colleagues",
    "acquaintances",
    "neutral",
    "prefer_to_avoid",
    "strong_dislike",
    "strict_conflict",
)

DEFAULT_RELATIONSHIP_WEIGHTS: dict[str, int] = {
    "immediate_family": 10,
    "close_friends": 8,
    "extended_family": 6,
    "colleagues": 4,
    "acquaintances": 2,
    "neutral": 0,
    "prefer_to_avoid": -5,
    "strong_dislike": -10,
}

RELATIONSHIP_LABELS: dict[str, str] = {
    "immediate_family": "Immediate Family (+10)",
    "close_friends": "Close Friends (+8)",
    "extended_family": "Extended Family (+6)",
    "colleagues": "Colleagues (+4)",
    "acquaintances": "Acquaintances (+2)",
    "neutral": "Neutral / Unknown (0)",
    "prefer_to_avoid": "Prefer to Avoid (-5)",
    "strong_dislike": "Strong Dislike (-10)",
    "strict_conflict": "Strict Conflict (Hard Constraint)",
}


@dataclass
class RelationshipEdge:
    """Explicit organiser-defined social relationship between two guests."""

    guest_a: int
    guest_b: int
    relation_type: str = "close_friends"
    weight: Optional[int] = None
    group_id: Optional[str] = None
    relationship_type: Optional[str] = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.relationship_type is not None:
            self.relation_type = str(self.relationship_type).strip().lower()
        else:
            self.relation_type = str(self.relation_type).strip().lower()
        if self.relation_type not in RELATIONSHIP_TYPES:
            raise ValueError(
                f"Unsupported relation_type '{self.relation_type}'. Expected one of {RELATIONSHIP_TYPES}."
            )
        self.relationship_type = self.relation_type

    def canonical_pair(self) -> tuple[int, int]:
        a, b = int(self.guest_a), int(self.guest_b)
        return (a, b) if a <= b else (b, a)

    @property
    def is_hard_conflict(self) -> bool:
        return self.relation_type == "strict_conflict"

    def resolve_weight(
        self, custom_type_weights: Optional[dict[str, int]] = None
    ) -> int:
        """Return effective signed integer weight (0 for strict_conflict, which is enforced hard)."""
        if self.is_hard_conflict:
            return 0
        if self.weight is not None:
            return int(self.weight)
        lookup = (
            {**DEFAULT_RELATIONSHIP_WEIGHTS, **custom_type_weights}
            if custom_type_weights
            else DEFAULT_RELATIONSHIP_WEIGHTS
        )
        return int(lookup.get(self.relation_type, 0))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RelationshipEdge":
        raw_type = data.get("relation_type") or data.get("relationship_type") or "close_friends"
        rtype = str(raw_type).strip().lower()
        if rtype not in RELATIONSHIP_TYPES:
            raise ValueError(
                f"Unsupported relation_type '{rtype}'. Expected one of {RELATIONSHIP_TYPES}."
            )
        raw_w = data.get("weight")
        return cls(
            guest_a=int(data["guest_a"]),
            guest_b=int(data["guest_b"]),
            relation_type=rtype,
            weight=int(raw_w) if raw_w is not None else None,
            group_id=str(data["group_id"]).strip() if data.get("group_id") else None,
        )

    def to_dict(self) -> dict[str, Any]:
        a, b = self.canonical_pair()
        return {
            "guest_a": a,
            "guest_b": b,
            "relation_type": self.relation_type,
            "relationship_type": self.relation_type,
            "weight": self.weight,
            "group_id": self.group_id,
        }


@dataclass
class RelationshipGroup:
    """Named social cluster (e.g., College Friends) expanding into sparse pairwise edges."""

    group_id: str = ""
    label: str = ""
    member_ids: list[int] = field(default_factory=list)
    relation_type: str = "close_friends"
    weight: Optional[int] = None
    id: Optional[str] = field(default=None, repr=False)
    name: Optional[str] = field(default=None, repr=False)
    relationship_type: Optional[str] = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.id and not self.group_id:
            self.group_id = str(self.id).strip()
        if self.name and not self.label:
            self.label = str(self.name).strip()
        if not self.label:
            self.label = self.group_id
        if self.relationship_type is not None:
            self.relation_type = str(self.relationship_type).strip().lower()
        else:
            self.relation_type = str(self.relation_type).strip().lower()
        if self.relation_type not in RELATIONSHIP_TYPES:
            raise ValueError(
                f"Unsupported group relation_type '{self.relation_type}'. Expected one of {RELATIONSHIP_TYPES}."
            )
        self.id = self.group_id
        self.name = self.label
        self.relationship_type = self.relation_type
        self.member_ids = sorted({int(m) for m in self.member_ids})

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RelationshipGroup":
        raw_type = data.get("relation_type") or data.get("relationship_type") or "close_friends"
        rtype = str(raw_type).strip().lower()
        if rtype not in RELATIONSHIP_TYPES:
            raise ValueError(
                f"Unsupported group relation_type '{rtype}'. Expected one of {RELATIONSHIP_TYPES}."
            )
        raw_w = data.get("weight")
        gid = str(data.get("group_id") or data.get("id") or "").strip()
        lbl = str(data.get("label") or data.get("name") or gid).strip()
        dedup_members = sorted({int(m) for m in data.get("member_ids", [])})
        return cls(
            group_id=gid,
            label=lbl,
            member_ids=dedup_members,
            relation_type=rtype,
            weight=int(raw_w) if raw_w is not None else None,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_id": self.group_id,
            "id": self.group_id,
            "label": self.label,
            "name": self.label,
            "member_ids": list(self.member_ids),
            "relation_type": self.relation_type,
            "relationship_type": self.relation_type,
            "weight": self.weight,
        }


@dataclass(frozen=True)
class ResolvedRelationship:
    """Canonical deduplicated edge between two active guests ready for solver & validator use."""

    guest_a: int
    guest_b: int
    relation_type: str
    raw_weight: int
    effective_objective_weight: int
    is_hard_conflict: bool
    superseded_by_family_group: bool
    group_id: Optional[str] = None
    source: str = "pairwise"

    @property
    def relationship_type(self) -> str:
        return self.relation_type

    @property
    def weight(self) -> int:
        return self.raw_weight


def build_sparse_relationship_graph(
    active_guest_map: dict[int, Any],
    relationships: list[RelationshipEdge],
    relationship_groups: list[RelationshipGroup],
    family_split_weight: int = 100,
    relationship_type_weights: Optional[dict[str, int]] = None,
) -> tuple[list[ResolvedRelationship], dict[int, dict[int, ResolvedRelationship]], set[tuple[int, int]]]:
    """Build a canonical deduplicated sparse graph over active guests.

    Precedence & anti-double-counting rules:
    1. Explicit pairwise `relationships` override `relationship_groups` on the same unordered pair.
       If duplicate pairwise entries exist for `(a, b)`:
       - `strict_conflict` always wins (safety first: never silently relax a hard conflict).
       - Otherwise the last declared pairwise entry wins (clean update semantics).
    2. Self-edges (`a == b`) and edges referencing inactive/cancelled/unknown guests are ignored.
    3. Family double-count prevention: If `ga` and `gb` share the same non-null `family_id` AND
       `family_split_weight > 0` AND the resolved weight is positive (`> 0`), `effective_objective_weight`
       is set to `0` (`superseded_by_family_group=True`) so intra-family cohesion is not penalised twice
       via both `family_split` and `relationships`. Negative weights (`< 0`) and `strict_conflict` remain
       100% active even within the same family.
    """
    canonical_edges: dict[tuple[int, int], RelationshipEdge] = {}

    # 1. Expand social groups first (lower precedence than explicit pairwise edges)
    for grp in relationship_groups:
        active_members = [m for m in grp.member_ids if m in active_guest_map]
        for idx in range(len(active_members)):
            for jdx in range(idx + 1, len(active_members)):
                a, b = active_members[idx], active_members[jdx]
                pair = (a, b) if a < b else (b, a)
                canonical_edges[pair] = RelationshipEdge(
                    guest_a=pair[0],
                    guest_b=pair[1],
                    relation_type=grp.relation_type,
                    weight=grp.weight,
                    group_id=grp.group_id,
                )

    # 2. Apply explicit pairwise relationships (higher precedence; strict_conflict never overridden)
    explicit_pair_set: set[tuple[int, int]] = set()
    for edge in relationships:
        a, b = edge.canonical_pair()
        if a == b or a not in active_guest_map or b not in active_guest_map:
            continue
        explicit_pair_set.add((a, b))
        existing = canonical_edges.get((a, b))
        if existing is not None and existing.is_hard_conflict and not edge.is_hard_conflict:
            # Never downgrade a declared strict_conflict via duplicate soft edge
            continue
        canonical_edges[(a, b)] = RelationshipEdge(
            guest_a=a,
            guest_b=b,
            relation_type=edge.relation_type,
            weight=edge.weight,
            group_id=edge.group_id,
        )

    resolved_list: list[ResolvedRelationship] = []
    adjacency: dict[int, dict[int, ResolvedRelationship]] = {}
    hard_conflicts: set[tuple[int, int]] = set()

    for (a, b) in sorted(canonical_edges.keys()):
        e = canonical_edges[(a, b)]
        src = "group" if (e.group_id and (a, b) not in explicit_pair_set) else "pairwise"
        if e.is_hard_conflict:
            hard_conflicts.add((a, b))
            res = ResolvedRelationship(
                guest_a=a,
                guest_b=b,
                relation_type="strict_conflict",
                raw_weight=0,
                effective_objective_weight=0,
                is_hard_conflict=True,
                superseded_by_family_group=False,
                group_id=e.group_id,
                source=src,
            )
        else:
            raw_w = e.resolve_weight(relationship_type_weights)
            ga = active_guest_map[a]
            gb = active_guest_map[b]
            same_family = bool(
                ga.family_id and gb.family_id and ga.family_id == gb.family_id
            )
            superseded = bool(same_family and family_split_weight > 0 and raw_w > 0)
            eff_w = 0 if superseded else raw_w
            res = ResolvedRelationship(
                guest_a=a,
                guest_b=b,
                relation_type=e.relation_type,
                raw_weight=raw_w,
                effective_objective_weight=eff_w,
                is_hard_conflict=False,
                superseded_by_family_group=superseded,
                group_id=e.group_id,
                source=src,
            )

        resolved_list.append(res)
        adjacency.setdefault(a, {})[b] = res
        adjacency.setdefault(b, {})[a] = res

    return resolved_list, adjacency, hard_conflicts
