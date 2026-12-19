"""Generalised event configuration and modular typed constraint configuration engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Optional

EVENT_TYPES: tuple[str, ...] = (
    "wedding",
    "reception",
    "conference",
    "corporate_event",
    "custom",
)

EVENT_TYPE_LABELS: dict[str, str] = {
    "wedding": "Wedding Ceremony",
    "reception": "Wedding Reception / Banquet",
    "conference": "Conference / Summit",
    "corporate_event": "Corporate Gala / Offsite",
    "custom": "Custom Event",
}

ConstraintKind = Literal["hard", "soft"]


@dataclass(frozen=True)
class ConstraintRuleSchema:
    """Metadata schema describing a hard or soft seating constraint."""

    id: str
    label: str
    kind: ConstraintKind
    description: str
    weight_key: Optional[str] = None
    default_weight: Optional[int] = None
    configurable_enable: bool = True


CONSTRAINT_CATALOG: list[ConstraintRuleSchema] = [
    ConstraintRuleSchema(
        id="unique_allocation",
        label="Unique Guest Allocation (H1)",
        kind="hard",
        description="Every active guest must receive exactly one valid table seat.",
        configurable_enable=False,
    ),
    ConstraintRuleSchema(
        id="table_capacity",
        label="Table Capacity (H2)",
        kind="hard",
        description="Allocated physical seat-units must never exceed table capacity minus reserved seats.",
        configurable_enable=False,
    ),
    ConstraintRuleSchema(
        id="wheelchair_accessibility",
        label="Accessibility & Bays (H3)",
        kind="hard",
        description="Wheelchair/step-free guests require accessible tables within wheelchair bay limits.",
        configurable_enable=False,
    ),
    ConstraintRuleSchema(
        id="mandatory_separation",
        label="Mandatory Guest Separation (H4)",
        kind="hard",
        description="Conflicting guests (conflicts list or strict_conflict edges) must never share a table.",
        configurable_enable=False,
    ),
    ConstraintRuleSchema(
        id="mandatory_grouping",
        label="Mandatory Sit-Together Grouping",
        kind="hard",
        description="Guests linked via must_sit_with (e.g. caregiver, minor, interpreter) must share a table.",
    ),
    ConstraintRuleSchema(
        id="table_availability",
        label="Table Availability (H5)",
        kind="hard",
        description="Unavailable or offline tables cannot receive any guests.",
        configurable_enable=False,
    ),
    ConstraintRuleSchema(
        id="locked_assignments",
        label="Locked Seating Assignments (H6)",
        kind="hard",
        description="Guests manually locked to a table must remain at their assigned table.",
        configurable_enable=False,
    ),
    ConstraintRuleSchema(
        id="reserved_seats",
        label="Reserved Host / VIP Buffer Seats",
        kind="hard",
        description="Hold reserved_seats at each table out of general allocation capacity.",
    ),
    ConstraintRuleSchema(
        id="grandparent_comfort",
        label="Mandatory Grandparent Warm & Draught-Free",
        kind="hard",
        description="When enabled, strictly forbids seating grandparents at unheated or draughty tables; otherwise treated as high-priority soft comfort.",
    ),
    ConstraintRuleSchema(
        id="cancelled_excluded",
        label="Cancelled Guests Excluded (H7)",
        kind="hard",
        description="Cancelled guests are excluded from all table assignments.",
        configurable_enable=False,
    ),
    ConstraintRuleSchema(
        id="family_grouping",
        label="Family Grouping",
        kind="soft",
        description="Penalise splitting members sharing a family_id across multiple tables.",
        weight_key="family_split",
        default_weight=100,
    ),
    ConstraintRuleSchema(
        id="social_groups_grouping",
        label="Overlapping Social Groups",
        kind="soft",
        description="Keep members of shared social_groups tags (e.g. college circle, committee) at fewer tables.",
        weight_key="social_group_split",
        default_weight=60,
    ),
    ConstraintRuleSchema(
        id="relationship_compatibility",
        label="Weighted Social Relationship Graph",
        kind="soft",
        description="Reward positive social ties seated together and penalise co-seated dislikes.",
        weight_key="relationship_scale",
        default_weight=1,
    ),
    ConstraintRuleSchema(
        id="comfort_preferences",
        label="Thermal & Venue Comfort Preferences",
        kind="soft",
        description="Seat elderly/warm-preferring guests near heaters and match fan/shade/quiet preferences.",
        weight_key="elderly_no_heater",
        default_weight=50,
    ),
    ConstraintRuleSchema(
        id="vip_stage_proximity",
        label="VIP Stage / Focal Proximity",
        kind="soft",
        description="Prefer tables closer to the stage/podium weighted by guest vip_priority.",
        weight_key="vip_distance",
        default_weight=0,
    ),
    ConstraintRuleSchema(
        id="minimum_movement",
        label="Minimum Guest Relocation",
        kind="soft",
        description="Avoid relocating previously seated guests during live-event changes.",
        weight_key="guest_movement",
        default_weight=80,
    ),
    ConstraintRuleSchema(
        id="spatial_proximity",
        label="Spatial Coordinate Proximity",
        kind="soft",
        description="Prefer co-locating related family members on nearby venue (x, y) tables when coordinates exist.",
        weight_key="spatial_distance",
        default_weight=0,
    ),
]


@dataclass
class ConstraintConfig:
    """Organiser-configurable hard/soft rule switches (hard rules never silently relaxed)."""

    # Hard constraints (compulsory when enabled)
    unique_allocation: bool = True
    table_capacity: bool = True
    wheelchair_accessibility: bool = True
    mandatory_separation: bool = True
    mandatory_grouping: bool = True
    table_availability: bool = True
    locked_assignments: bool = True
    reserved_seats: bool = True
    grandparent_comfort: bool = False
    cancelled_excluded: bool = True

    # Soft preferences
    family_grouping: bool = True
    social_groups_grouping: bool = True
    relationship_compatibility: bool = True
    comfort_preferences: bool = True
    vip_stage_proximity: bool = True
    minimum_movement: bool = True
    spatial_proximity: bool = False

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> "ConstraintConfig":
        if not data:
            return cls()
        return cls(
            unique_allocation=bool(data.get("unique_allocation", True)),
            table_capacity=bool(data.get("table_capacity", True)),
            wheelchair_accessibility=bool(data.get("wheelchair_accessibility", True)),
            mandatory_separation=bool(data.get("mandatory_separation", True)),
            mandatory_grouping=bool(data.get("mandatory_grouping", True)),
            table_availability=bool(data.get("table_availability", True)),
            locked_assignments=bool(data.get("locked_assignments", True)),
            reserved_seats=bool(data.get("reserved_seats", True)),
            grandparent_comfort=bool(data.get("grandparent_comfort", False)),
            cancelled_excluded=bool(data.get("cancelled_excluded", True)),
            family_grouping=bool(data.get("family_grouping", True)),
            social_groups_grouping=bool(data.get("social_groups_grouping", True)),
            relationship_compatibility=bool(data.get("relationship_compatibility", True)),
            comfort_preferences=bool(data.get("comfort_preferences", True)),
            vip_stage_proximity=bool(data.get("vip_stage_proximity", True)),
            minimum_movement=bool(data.get("minimum_movement", True)),
            spatial_proximity=bool(data.get("spatial_proximity", False)),
        )

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


@dataclass
class EventConfig:
    """High-level configuration metadata for a real-world seating event."""

    event_name: str = "Untitled Seating Event"
    event_type: str = "wedding"
    default_table_capacity: int = 10
    reserved_seats_default: int = 0
    optimisation_mode: str = "weighted"
    allocation_mode: str = "best_possible"  # "best_possible" | "strict"
    available_movable_heaters: int = 0
    heater_tables_per_unit: int = 1
    notes: str = ""
    venue_landmarks: list[str] = field(
        default_factory=lambda: ["stage", "entrance", "heater", "buffet"]
    )

    def __post_init__(self) -> None:
        et = str(self.event_type or "custom").strip().lower()
        self.event_type = et if et in EVENT_TYPES else "custom"
        self.default_table_capacity = max(1, int(self.default_table_capacity))
        self.reserved_seats_default = max(0, int(self.reserved_seats_default))
        if self.optimisation_mode not in ("weighted", "lexicographic"):
            self.optimisation_mode = "weighted"
        am = str(self.allocation_mode or "best_possible").strip().lower()
        self.allocation_mode = am if am in ("best_possible", "strict") else "best_possible"
        self.available_movable_heaters = max(0, int(self.available_movable_heaters or 0))
        self.heater_tables_per_unit = max(1, int(self.heater_tables_per_unit or 1))

    @classmethod
    def from_dict(
        cls, data: Optional[dict[str, Any]], fallback_name: str = ""
    ) -> "EventConfig":
        if not data:
            return cls(event_name=fallback_name or "Untitled Seating Event")
        raw_landmarks = data.get("venue_landmarks")
        landmarks = (
            [str(x).strip() for x in raw_landmarks if str(x).strip()]
            if isinstance(raw_landmarks, list)
            else ["stage", "entrance", "heater", "buffet"]
        )
        return cls(
            event_name=str(data.get("event_name") or fallback_name or "Untitled Seating Event"),
            event_type=str(data.get("event_type", "wedding")),
            default_table_capacity=int(data.get("default_table_capacity", 10)),
            reserved_seats_default=int(data.get("reserved_seats_default", 0)),
            optimisation_mode=str(data.get("optimisation_mode", "weighted")),
            allocation_mode=str(data.get("allocation_mode", "best_possible")),
            available_movable_heaters=max(0, int(data.get("available_movable_heaters", 0) or 0)),
            heater_tables_per_unit=max(1, int(data.get("heater_tables_per_unit", 1) or 1)),
            notes=str(data.get("notes", "")),
            venue_landmarks=landmarks,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Starter preference profiles per event type — all solved by the SAME unified engine!
EVENT_TYPE_PROFILES: dict[str, dict[str, Any]] = {
    "wedding": {
        "label": "Wedding Ceremony",
        "default_table_capacity": 10,
        "weights": {
            "family_split": 100,
            "social_group_split": 60,
            "elderly_no_heater": 50,
            "warm_preference": 15,
            "comfort_facility": 25,
            "vip_distance": 20,
            "guest_movement": 200,
            "relationship_scale": 1,
            "spatial_distance": 0,
        },
        "zones": ["Mandap Front", "East Courtyard", "Garden Canopy", "Heater Pavilion"],
    },
    "reception": {
        "label": "Wedding Reception / Banquet",
        "default_table_capacity": 10,
        "weights": {
            "family_split": 90,
            "social_group_split": 75,
            "elderly_no_heater": 50,
            "warm_preference": 20,
            "comfort_facility": 25,
            "vip_distance": 30,
            "guest_movement": 200,
            "relationship_scale": 2,
            "spatial_distance": 0,
        },
        "zones": ["Stage Front", "Royal Darbar", "Terrace Lounge", "Family Pavilion"],
    },
    "conference": {
        "label": "Conference / Summit",
        "default_table_capacity": 8,
        "weights": {
            "family_split": 40,
            "social_group_split": 90,
            "elderly_no_heater": 20,
            "warm_preference": 10,
            "comfort_facility": 30,
            "vip_distance": 45,
            "guest_movement": 150,
            "relationship_scale": 3,
            "spatial_distance": 0,
        },
        "zones": ["Keynote Front", "Track A Hall", "Track B Hall", "Networking Bay"],
    },
    "corporate_event": {
        "label": "Corporate Gala / Offsite",
        "default_table_capacity": 8,
        "weights": {
            "family_split": 50,
            "social_group_split": 85,
            "elderly_no_heater": 25,
            "warm_preference": 10,
            "comfort_facility": 25,
            "vip_distance": 35,
            "guest_movement": 180,
            "relationship_scale": 2,
            "spatial_distance": 0,
        },
        "zones": ["Executive Row", "Main Ballroom", "Atrium", "Patio"],
    },
    "custom": {
        "label": "Custom Event",
        "default_table_capacity": 10,
        "weights": {
            "family_split": 100,
            "social_group_split": 60,
            "elderly_no_heater": 50,
            "warm_preference": 15,
            "comfort_facility": 25,
            "vip_distance": 20,
            "guest_movement": 200,
            "relationship_scale": 1,
            "spatial_distance": 0,
        },
        "zones": ["Zone A", "Zone B", "Zone C", "Zone D"],
    },
}


def constraint_catalog_dicts() -> list[dict[str, Any]]:
    """Serialize the constraint schema catalog for API / UI discovery."""
    return [asdict(rule) for rule in CONSTRAINT_CATALOG]
