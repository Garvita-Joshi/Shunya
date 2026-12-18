"""Synthetic Indian wedding scenario and unexpected-arrival generators."""

from __future__ import annotations

import random

from .constraints import EVENT_TYPE_PROFILES, ConstraintConfig, EventConfig
from .models import Guest, SeatingProblem, SolverWeights, Table
from .relationships import RelationshipEdge, RelationshipGroup

SURNAMES = [
    "Sharma", "Verma", "Kapoor", "Mehta", "Gupta", "Patel", "Nair", "Joshi",
    "Malhotra", "Singhania", "Bansal", "Chopra", "Desai", "Kulkarni", "Reddy",
    "Iyer", "Bhatia", "Agarwal", "Chatterjee", "Sen", "Rao", "Trivedi",
]

FIRST_NAMES = [
    "Aarav", "Priya", "Rohan", "Ananya", "Vikram", "Meera", "Kabir", "Neha",
    "Arjun", "Diya", "Rajesh", "Sunita", "Kavya", "Harish", "Kamala", "Rekha",
    "Mahesh", "Nisha", "Rhea", "Suresh", "Pooja", "Dev", "Mohan", "Geeta",
    "Siddharth", "Tanya", "Amit", "Kiran", "Deepak", "Isha", "Vivek", "Sneha",
    "Aditi", "Samir", "Maya", "Nikhil", "Shruti", "Pranav", "Ritika", "Yash",
]

ELDER_PREFIXES = ["Dadi", "Dada", "Nani", "Nana", "Buaji", "Chacha", "Chachi", "Mausaji", "Mausiji", "Tauji"]


def generate_social_relationships(
    guests: list[Guest],
    seed: int = 42,
) -> tuple[list[RelationshipEdge], list[RelationshipGroup]]:
    """Generate realistic sparse cross-family social ties for synthetic benchmarks and opt-in demos."""
    rng = random.Random(seed + 7919)
    active = [g for g in guests if not g.cancelled]
    if len(active) < 4:
        return [], []

    existing_conflicts: set[tuple[int, int]] = set()
    for g in active:
        for cid in g.conflicts:
            pair = (min(g.id, cid), max(g.id, cid))
            existing_conflicts.add(pair)

    edges: list[RelationshipEdge] = []
    used_pairs: set[tuple[int, int]] = set(existing_conflicts)

    # Create 1-3 small friend/colleague circles (size 3..4) across different families
    groups: list[RelationshipGroup] = []
    num_groups = max(1, min(4, len(active) // 25))
    pool = list(active)
    rng.shuffle(pool)
    cursor = 0
    group_Specs = [
        ("GRP_COLLEGE", "College Batchmates", "close_friends"),
        ("GRP_OFFICE", "Work Colleagues", "colleagues"),
        ("GRP_COUSINS", "Cousin Circle", "extended_family"),
        ("GRP_NEIGHBOURS", "Jaipur Neighbours", "acquaintances"),
    ]
    for idx in range(num_groups):
        gid_str, g_name, g_type = group_Specs[idx % len(group_Specs)]
        members: list[int] = []
        seen_fams: set[str] = set()
        while cursor < len(pool) and len(members) < 4:
            cand = pool[cursor]
            cursor += 1
            if cand.family_id and cand.family_id in seen_fams:
                continue
            if any((min(cand.id, m), max(cand.id, m)) in existing_conflicts for m in members):
                continue
            members.append(cand.id)
            if cand.family_id:
                seen_fams.add(cand.family_id)
        if len(members) >= 3:
            groups.append(
                RelationshipGroup(
                    id=f"{gid_str}_{idx + 1}",
                    name=g_name if idx == 0 else f"{g_name} {idx + 1}",
                    relationship_type=g_type,
                    member_ids=members,
                )
            )
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    used_pairs.add((min(members[i], members[j]), max(members[i], members[j])))

    # Add sparse pairwise edges (~0.6 edges per guest: positive ties & soft dislikes)
    target_edges = max(3, int(len(active) * 0.55))
    weighted_types = [
        ("close_friends", 0.30),
        ("extended_family", 0.22),
        ("colleagues", 0.18),
        ("acquaintances", 0.10),
        ("prefer_to_avoid", 0.12),
        ("strong_dislike", 0.08),
    ]
    rel_names = [t for t, _ in weighted_types]
    rel_probs = [p for _, p in weighted_types]

    attempts = 0
    while len(edges) < target_edges and attempts < target_edges * 12:
        attempts += 1
        ga, gb = rng.sample(active, 2)
        if ga.family_id and ga.family_id == gb.family_id:
            continue
        pair = (min(ga.id, gb.id), max(ga.id, gb.id))
        if pair in used_pairs:
            continue
        used_pairs.add(pair)
        rtype = rng.choices(rel_names, weights=rel_probs, k=1)[0]
        edges.append(
            RelationshipEdge(
                guest_a=pair[0],
                guest_b=pair[1],
                relationship_type=rtype,
            )
        )

    return edges, groups


def generate_wedding_scenario(
    num_guests: int = 50,
    num_tables: int = 6,
    table_capacity: int = 10,
    seed: int = 42,
    name: str = "",
    include_relationships: bool = False,
) -> SeatingProblem:
    """Generate a deterministic, realistic Indian wedding seating scenario."""
    rng = random.Random(seed)

    # Create tables with realistic warm/accessible/stage distribution
    tables: list[Table] = []
    heater_count = max(2, round(num_tables * 0.4))
    accessible_count = max(1, round(num_tables * 0.25))

    for idx in range(1, num_tables + 1):
        row = (idx - 1) // 4 + 1
        tables.append(
            Table(
                id=idx,
                capacity=table_capacity,
                near_heater=idx <= heater_count,
                accessible=idx <= accessible_count,
                distance_from_stage=row,
                available=True,
            )
        )

    # Create family groups + solo friends
    guests: list[Guest] = []
    guest_id = 101
    fam_idx = 1

    while len(guests) < num_guests:
        remaining = num_guests - len(guests)
        # 80% families (size 2..5), 20% solo guests
        if remaining >= 2 and rng.random() < 0.8:
            fam_size = min(remaining, rng.randint(2, 5))
            fam_id = f"F{fam_idx:02d}"
            surname = SURNAMES[(fam_idx - 1) % len(SURNAMES)]
            fam_idx += 1
            for member_num in range(fam_size):
                elderly = member_num == 0 and rng.random() < 0.45
                wheelchair = elderly and rng.random() < 0.28
                vip = fam_idx <= 4 and member_num < 2
                first = rng.choice(FIRST_NAMES)
                display = f"{rng.choice(ELDER_PREFIXES)} {first} {surname}" if elderly else f"{first} {surname}"
                guests.append(
                    Guest(
                        id=guest_id,
                        name=display,
                        family_id=fam_id,
                        elderly=elderly,
                        wheelchair=wheelchair,
                        vip=vip,
                    )
                )
                guest_id += 1
        else:
            first = rng.choice(FIRST_NAMES)
            surname = rng.choice(SURNAMES)
            guests.append(
                Guest(
                    id=guest_id,
                    name=f"{first} {surname}",
                    family_id=None,
                    elderly=rng.random() < 0.1,
                    wheelchair=False,
                    vip=rng.random() < 0.08,
                )
            )
            guest_id += 1

    # Cap wheelchair guests to comfortably fit accessible capacity (leave 20% headroom for arrivals)
    accessible_seats = sum(t.capacity for t in tables if t.accessible)
    max_wheelchair = max(1, int(accessible_seats * 0.6))
    wc_guests = [g for g in guests if g.wheelchair]
    for extra in wc_guests[max_wheelchair:]:
        extra.wheelchair = False

    # Add realistic cross-family interpersonal conflicts (~1 conflict per 8 guests)
    num_conflicts = max(2, num_guests // 8)
    attempts = 0
    added_pairs: set[tuple[int, int]] = set()
    while len(added_pairs) < num_conflicts and attempts < num_conflicts * 10:
        attempts += 1
        ga, gb = rng.sample(guests, 2)
        if ga.family_id and ga.family_id == gb.family_id:
            continue
        pair = (min(ga.id, gb.id), max(ga.id, gb.id))
        if pair in added_pairs:
            continue
        added_pairs.add(pair)
        ga.conflicts.append(gb.id)
        gb.conflicts.append(ga.id)

    relationships: list[RelationshipEdge] = []
    relationship_groups: list[RelationshipGroup] = []
    if include_relationships:
        relationships, relationship_groups = generate_social_relationships(guests, seed=seed)

    return SeatingProblem(
        name=name or f"Synthetic Shaadi ({num_guests} guests, {num_tables} tables)",
        weights=SolverWeights(
            family_split=100,
            elderly_no_heater=50,
            guest_movement=200,
            vip_distance=0,
        ),
        guests=guests,
        tables=tables,
        relationships=relationships,
        relationship_groups=relationship_groups,
    )


def generate_event_scenario(
    event_name: str = "Real-World Event",
    event_type: str = "wedding",
    num_guests: int = 36,
    num_tables: int = 5,
    default_capacity: int = 10,
    reserved_seats_default: int = 0,
    seed: int = 2026,
    include_relationships: bool = True,
    variable_capacities: bool = True,
) -> SeatingProblem:
    """Generate a rich, generalised mixed-constraint real-world event scenario.

    Combines variable table capacities, reserved host/VIP seats, venue zones,
    overlapping social groups, accessibility + wheelchair bays, elderly/grandparents,
    facility comfort preferences (heater/fan/shade), VIP priorities, mandatory
    sit-together companions, conflicts, and weighted social relationships.
    """
    rng = random.Random(seed)
    profile = EVENT_TYPE_PROFILES.get(event_type, EVENT_TYPE_PROFILES["custom"])
    zones = profile.get("zones", ["Main Hall", "East Wing", "Garden", "Stage Front"])
    prof_weights = dict(profile["weights"])

    tables: list[Table] = []
    heater_count = max(1, round(num_tables * 0.45))
    acc_count = max(1, round(num_tables * 0.3))

    for idx in range(1, num_tables + 1):
        row = (idx - 1) // 4 + 1
        delta = rng.choice([-2, 0, 0, 2]) if (variable_capacities and default_capacity >= 6) else 0
        cap = max(4, default_capacity + delta)
        res = min(max(0, cap - 2), reserved_seats_default)
        is_heater = idx <= heater_count
        is_acc = idx <= acc_count
        facs = []
        if is_heater:
            facs.append("heater")
        if rng.random() < 0.65:
            facs.append("fan")
        if rng.random() < 0.60:
            facs.append("shade")
        tables.append(
            Table(
                id=idx,
                name=f"Table {idx}",
                capacity=cap,
                reserved_seats=res,
                near_heater=is_heater,
                accessible=is_acc,
                draught_free=is_heater or rng.random() < 0.75,
                wheelchair_spots=max(2, cap // 4) if is_acc else 0,
                distance_from_stage=row,
                available=True,
                facilities=facs,
                zone=zones[(idx - 1) % len(zones)],
                x=float(((idx - 1) % 4) * 140 + 80),
                y=float(((idx - 1) // 4) * 140 + 80),
                landmark_distances={"stage": float(row), "entrance": float(max(1, 5 - row))},
            )
        )

    # Ensure enough total allocatable capacity for num_guests + safety margin
    total_allocatable = sum(max(0, t.capacity - t.reserved_seats) for t in tables)
    if total_allocatable < num_guests + max(2, num_guests // 10):
        deficit = (num_guests + max(2, num_guests // 10)) - total_allocatable
        per_table = (deficit + num_tables - 1) // max(1, num_tables)
        for t in tables:
            t.capacity += per_table

    if event_type in ("conference", "corporate_event"):
        group_pool = ["Keynote Track", "AI Systems", "Cloud Infra", "Founders Circle", "Design Guild"]
    else:
        group_pool = ["College Friends", "Sangeet Core", "Jaipur Neighbours", "Office Crew", "Cousins"]

    guests: list[Guest] = []
    guest_id = 101
    fam_idx = 1
    while len(guests) < num_guests:
        remaining = num_guests - len(guests)
        if remaining >= 2 and rng.random() < 0.65:
            fam_size = min(remaining, rng.randint(2, 4))
            fam_id = f"F{fam_idx:02d}"
            surname = SURNAMES[(fam_idx - 1) % len(SURNAMES)]
            fam_idx += 1
            for m_idx in range(fam_size):
                elderly = m_idx == 0 and rng.random() < 0.35
                grandparent = elderly and rng.random() < 0.45
                wheelchair = elderly and rng.random() < 0.30
                vip_prio = 2 if (fam_idx <= 2 and m_idx == 0) else (1 if rng.random() < 0.15 else 0)
                first = rng.choice(FIRST_NAMES)
                display = f"{rng.choice(ELDER_PREFIXES)} {first} {surname}" if elderly else f"{first} {surname}"
                sgs = rng.sample(group_pool, k=rng.choice([0, 1, 1, 2]))
                comforts = []
                if rng.random() < 0.25:
                    comforts.append(rng.choice(["fan", "shade"]))
                guests.append(
                    Guest(
                        id=guest_id,
                        name=display,
                        family_id=fam_id,
                        elderly=elderly,
                        grandparent=grandparent,
                        wheelchair=wheelchair,
                        prefers_warm=elderly or rng.random() < 0.15,
                        space_required=2 if wheelchair else 1,
                        vip=vip_prio > 0,
                        vip_priority=vip_prio,
                        age_category="senior" if elderly else "adult",
                        social_groups=sgs,
                        comfort_preferences=comforts,
                    )
                )
                guest_id += 1
        else:
            first = rng.choice(FIRST_NAMES)
            surname = rng.choice(SURNAMES)
            vip_prio = 2 if rng.random() < 0.08 else (1 if rng.random() < 0.18 else 0)
            sgs = rng.sample(group_pool, k=rng.choice([1, 1, 2]))
            guests.append(
                Guest(
                    id=guest_id,
                    name=f"{first} {surname}",
                    family_id=None,
                    elderly=rng.random() < 0.08,
                    vip=vip_prio > 0,
                    vip_priority=vip_prio,
                    age_category="adult",
                    social_groups=sgs,
                    comfort_preferences=[rng.choice(["fan", "shade"])] if rng.random() < 0.2 else [],
                )
            )
            guest_id += 1

    # Cap wheelchair & grandparent counts within available venue capacity safely
    acc_spots = sum(t.wheelchair_spots or t.capacity for t in tables if t.accessible)
    wc_guests = [g for g in guests if g.wheelchair]
    for extra in wc_guests[max(1, acc_spots // 2) :]:
        extra.wheelchair = False
        extra.accessibility_needs = []
        extra.space_required = 1

    warm_df_cap = sum(max(0, t.capacity - t.reserved_seats) for t in tables if t.near_heater and t.draught_free)
    gp_guests = [g for g in guests if g.grandparent]
    for extra in gp_guests[max(1, warm_df_cap // 3) :]:
        extra.grandparent = False

    # Link one mandatory companion pair (e.g. caregiver + elderly/wheelchair guest) if >= 6 guests
    if len(guests) >= 6:
        wc_or_gp = next((g for g in guests if g.wheelchair or g.grandparent), guests[0])
        companion = next(
            (g for g in guests if g.id != wc_or_gp.id and not g.wheelchair and not g.grandparent),
            None,
        )
        if companion is not None:
            wc_or_gp.must_sit_with = [companion.id]
            companion.must_sit_with = [wc_or_gp.id]

    # Realistic conflicts across non-mandatory pairs
    must_pairs = {
        (min(g.id, m), max(g.id, m)) for g in guests for m in g.must_sit_with
    }
    num_conflicts = max(1, num_guests // 10)
    added_conflicts: set[tuple[int, int]] = set()
    attempts = 0
    while len(added_conflicts) < num_conflicts and attempts < num_conflicts * 15:
        attempts += 1
        ga, gb = rng.sample(guests, 2)
        if ga.family_id and ga.family_id == gb.family_id:
            continue
        pair = (min(ga.id, gb.id), max(ga.id, gb.id))
        if pair in added_conflicts or pair in must_pairs:
            continue
        added_conflicts.add(pair)
        ga.conflicts.append(gb.id)
        gb.conflicts.append(ga.id)

    rels, rel_groups = (
        generate_social_relationships(guests, seed=seed) if include_relationships else ([], [])
    )

    return SeatingProblem(
        name=event_name or f"{profile['label']} ({num_guests} guests, {num_tables} tables)",
        event_config=EventConfig(
            event_name=event_name or f"{profile['label']} ({num_guests} guests)",
            event_type=event_type,
            default_table_capacity=default_capacity,
            reserved_seats_default=reserved_seats_default,
            optimisation_mode="weighted",
        ),
        constraints=ConstraintConfig(),
        weights=SolverWeights.from_dict(prof_weights),
        guests=guests,
        tables=tables,
        relationships=rels,
        relationship_groups=rel_groups,
    )


def create_unexpected_guests(
    existing_guests: list[Guest],
    count: int = 5,
    seed: int | None = None,
) -> list[Guest]:
    """Create `count` realistic unexpected wedding arrivals (previous_table=None)."""
    rng = random.Random(seed)
    next_id = max((g.id for g in existing_guests), default=100) + 1

    existing_families = sorted({g.family_id for g in existing_guests if g.family_id})
    new_guests: list[Guest] = []

    for i in range(count):
        # First pair can belong to an existing family to make family-cohesion vs movement interesting
        if i < 2 and existing_families:
            fam_id = rng.choice(existing_families)
        elif count >= 3 and i >= count - 2:
            fam_id = f"NEW_{next_id // 10}"
        else:
            fam_id = None

        elderly = i == 0 or rng.random() < 0.25
        wheelchair = i == 0 and rng.random() < 0.5
        first = rng.choice(FIRST_NAMES)
        surname = rng.choice(SURNAMES)
        prefix = f"{rng.choice(ELDER_PREFIXES)} " if elderly else ""
        new_guests.append(
            Guest(
                id=next_id,
                name=f"{prefix}{first} {surname} (New)",
                family_id=fam_id,
                elderly=elderly,
                wheelchair=wheelchair,
                vip=False,
                conflicts=[],
                previous_table=None,
                locked=False,
            )
        )
        next_id += 1

    return new_guests
