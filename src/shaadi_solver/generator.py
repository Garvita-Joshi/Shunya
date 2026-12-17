"""Synthetic Indian wedding scenario and unexpected-arrival generators."""

from __future__ import annotations

import random

from .models import Guest, SeatingProblem, SolverWeights, Table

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


def generate_wedding_scenario(
    num_guests: int = 50,
    num_tables: int = 6,
    table_capacity: int = 10,
    seed: int = 42,
    name: str = "",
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
