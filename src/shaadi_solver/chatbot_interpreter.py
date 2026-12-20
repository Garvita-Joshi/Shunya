"""LLM + Deterministic Multilingual (English/Hinglish) Command Interpreter
for Shunya's Auto-Rickshaw Live-Event Reallocation & Diplomacy Chatbot.

Follows strict separation of concerns:
- The interpreter ONLY converts natural-language / voice-transcribed instructions
  into validated structured ReallocationEvent proposals.
- ReallocationService executes events atomically through CP-SAT + validator.
- Ambiguous names trigger clarification instead of guessing guest IDs.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Optional

import httpx

from .models import SeatingProblem

SYSTEM_PROMPT = """You are Shunya's Live-Event Seating & Diplomacy Operations Copilot.
Convert urgent coordinator messages (English or Hinglish) into a JSON object with:
{
  "assistant_reply": "Concise 1-2 sentence confirmation in friendly coordinator style",
  "ambiguities": ["Any ambiguous guest names requiring user clarification, else []"],
  "actions": [
    {
      "event_type": "<one of the supported event types>",
      "payload": { ... },
      "reason": "short tag explaining why"
    }
  ]
}

Supported event_type + payload schemas:
1. "cancel_guest": {"guest_id": int}
2. "add_guests": {"count": int} OR {"guests": [{"name": str, "family_id": str|null, "elderly": bool, "wheelchair": bool, "vip": bool}]}
3. "set_table_availability": {"table_id": int, "available": bool}
4. "update_table_facilities": {"table_id": int, "near_heater": bool|null, "draught_free": bool|null, "accessible": bool|null}
5. "set_guest_lock": {"guest_id": int, "locked": bool}
6. "upsert_relationship": {"guest_a": int, "guest_b": int, "relationship_type": "strict_conflict"|"strong_dislike"|"prefer_to_avoid"|"acquaintances"|"colleagues"|"extended_family"|"close_friends"|"immediate_family", "weight": int|null, "notes": str}
7. "set_must_sit_with": {"guest_a": int, "guest_b": int, "enabled": bool, "relationship_type": "immediate_family"|"close_friends"|"colleagues", "weight": int, "notes": str, "clear_conflicts": bool}
8. "add_table": {"capacity": int, "near_heater": bool, "accessible": bool, "draught_free": bool}

Rules:
- For urgent guest absence ("not coming", "cancel", "nahi aa raha"), emit cancel_guest.
- For broken/off heaters ("heater broken/not working on table X"), emit update_table_facilities with near_heater=false.
- For broken/unavailable tables, emit set_table_availability with available=false.
- For worsened relations / conflict ("relation not same", "cannot allocate together", "fight"), emit upsert_relationship with "strict_conflict" (or "strong_dislike" if soft).
- For diplomacy / business deals / rishta matchmaking ("maintain business relation", "profitable deal", "rishta fix karne ke liye seat together", "White House diplomacy"), emit set_must_sit_with with enabled=true, relationship_type="colleagues" (business) or "immediate_family" (rishta/alliance), weight=15.
- NEVER invent guest IDs not present in the provided roster. If a first name matches multiple people, put a question in "ambiguities" and leave that guest's action out of "actions".
- Output ONLY valid JSON."""


def _find_guest_candidates(query: str, problem: SeatingProblem) -> list[dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return []
    active = [g for g in problem.guests if not g.cancelled]

    # Exact numeric ID match (#101 or 101)
    id_match = re.fullmatch(r"#?(\d+)", q)
    if id_match:
        gid = int(id_match.group(1))
        return [
            {"id": g.id, "name": g.name, "family_id": g.family_id}
            for g in active
            if g.id == gid
        ]

    # Exact full name match
    exact = [
        {"id": g.id, "name": g.name, "family_id": g.family_id}
        for g in active
        if g.name.strip().lower() == q
    ]
    if exact:
        return exact

    # Substring / token prefix match
    partial = [
        {"id": g.id, "name": g.name, "family_id": g.family_id}
        for g in active
        if q in g.name.lower() or (g.family_id and q == g.family_id.lower())
    ]
    return partial


def _extract_mentions_from_text(text: str, problem: SeatingProblem) -> tuple[list[int], list[str]]:
    """Find uniquely matched guests in natural text and record any ambiguous first-name collisions."""
    low = text.lower()
    matched_ids: list[int] = []
    ambiguities: list[str] = []
    active = [g for g in problem.guests if not g.cancelled]

    # 1. Explicit #IDs or 'guest 101'
    for m in re.finditer(r"(?:#|guest\s+)(\d+)", low):
        gid = int(m.group(1))
        if any(g.id == gid for g in active) and gid not in matched_ids:
            matched_ids.append(gid)

    # 2. Full name matches (longest first so 'Aarav Sharma' beats 'Aarav'), grouping duplicates
    full_name_map: dict[str, list[Any]] = {}
    for g in active:
        norm_name = " ".join(g.name.strip().lower().split())
        if norm_name:
            full_name_map.setdefault(norm_name, []).append(g)

    consumed_spans: list[tuple[int, int]] = []
    for norm_name in sorted(full_name_map.keys(), key=len, reverse=True):
        cands = full_name_map[norm_name]
        pattern = re.compile(r"\b" + re.escape(norm_name) + r"\b")
        for m in pattern.finditer(low):
            span = (m.start(), m.end())
            if any(not (span[1] <= s[0] or span[0] >= s[1]) for s in consumed_spans):
                continue
            consumed_spans.append(span)
            already_specified = [c.id for c in cands if c.id in matched_ids]
            if already_specified:
                continue
            if len(cands) == 1:
                if cands[0].id not in matched_ids:
                    matched_ids.append(cands[0].id)
            else:
                names = ", ".join(
                    f"#{c.id} {c.name}" + (f" ({c.family_id})" if c.family_id else "")
                    for c in cands[:6]
                )
                msg = (
                    f"Multiple guests are named '{cands[0].name}': {names}. "
                    f"Please select the correct guest using their unique guest ID (e.g. '#{cands[0].id}')."
                )
                if msg not in ambiguities:
                    ambiguities.append(msg)

    # 3. First-name token matches if not already covered
    token_map: dict[str, list[Any]] = {}
    stop_tokens = {
        "the", "and", "not", "is", "are", "was", "for", "with", "near", "table", "guest",
        "heater", "broken", "working", "cancel", "remove", "add", "seat", "keep", "apart",
        "together", "deal", "business", "relation", "rishta", "fix", "karne", "liye", "nahi",
        "se", "ko", "aur", "ke", "saath", "bithao", "cannot", "same", "coming", "party",
        "white", "house", "diplomacy", "lock", "unlock", "new", "make", "between",
    }
    for g in active:
        first = g.name.strip().split()[0].lower()
        if len(first) >= 3 and first not in stop_tokens:
            token_map.setdefault(first, []).append(g)

    for first, cands in token_map.items():
        pattern = re.compile(r"\b" + re.escape(first) + r"\b")
        for m in pattern.finditer(low):
            span = (m.start(), m.end())
            if any(not (span[1] <= s[0] or span[0] >= s[1]) for s in consumed_spans):
                continue
            already_specified = [c.id for c in cands if c.id in matched_ids]
            if already_specified:
                consumed_spans.append(span)
                continue
            if len(cands) == 1:
                gid = cands[0].id
                if gid not in matched_ids:
                    matched_ids.append(gid)
                consumed_spans.append(span)
            else:
                names = ", ".join(
                    f"#{c.id} {c.name}" + (f" ({c.family_id})" if c.family_id else "")
                    for c in cands[:6]
                )
                msg = (
                    f"Multiple guests match '{first}': {names}. "
                    f"Please select the correct guest using their unique guest ID (e.g. '#{cands[0].id}')."
                )
                if msg not in ambiguities:
                    ambiguities.append(msg)

    return matched_ids, ambiguities


def _extract_table_ids(text: str, problem: SeatingProblem) -> list[int]:
    tids: list[int] = []
    known = {t.id for t in problem.tables}
    for m in re.finditer(r"\b(?:table|tbl|t)\s*#?\s*(\d+)\b", text.lower()):
        tid = int(m.group(1))
        if tid in known and tid not in tids:
            tids.append(tid)
    return tids


def parse_command_deterministic(
    message: str, problem: SeatingProblem
) -> dict[str, Any]:
    """Fallback deterministic NLP & Hinglish parser requiring zero external API calls."""
    text = message.strip()
    low = text.lower()
    guest_ids, ambiguities = _extract_mentions_from_text(text, problem)
    table_ids = _extract_table_ids(text, problem)

    actions: list[dict[str, Any]] = []
    replies: list[str] = []

    # Detect clauses or unified intent
    is_heater_issue = any(
        k in low for k in ("heater", "warm", "heating", "heat not working", "thanda", "accha nahi")
    ) and any(
        k in low for k in ("broken", "not working", "failed", "fail", "off", "dead", "kharab", "band", "down")
    )
    is_table_down = (not is_heater_issue) and bool(table_ids) and any(
        k in low for k in ("broken", "unavailable", "offline", "closed", "remove table", "band", "damaged", "not working")
    )
    is_add_table = any(k in low for k in ("add table", "new table", "extra table", "naya table"))

    is_cancel = any(
        k in low
        for k in (
            "not coming", "cancel", "cancelled", "canceled", "won't come", "wont come",
            "cannot come", "cant come", "absent", "dropped out", "nahi aa", "nhi aa",
            "missing", "sick", "remove guest",
        )
    )
    is_conflict = any(
        k in low
        for k in (
            "not the same", "cannot allocate", "can't allocate", "cant allocate", "apart",
            "separate", "fight", "conflict", "dislike", "avoid", "dushmani", "jhagda",
            "ladai", "don't seat near", "dont seat near", "never together", "away from",
        )
    )
    is_diplomacy = any(
        k in low
        for k in (
            "together", "sit together", "seat near", "seated near", "diploma", "business",
            "deal", "profitable", "alliance", "rishta", "fix karne", "saath", "white house",
            "matchmake", "partner", "vip tie", "maintain", "mandatory",
        )
    )
    is_walk_in = any(
        k in low
        for k in (
            "unexpected", "walk-in", "walk in", "arrived", "arriving", "new guest",
            "add guest", "extra guest", "just arrived", "aa gaya", "aa gaye",
        )
    )
    is_lock = any(k in low for k in ("lock", "freeze", "pin guest", "don't move"))
    is_unlock = "unlock" in low or "unpin" in low

    # 1. Broken heater on table(s)
    if is_heater_issue:
        targets = table_ids or [
            t.id for t in problem.tables if t.near_heater and t.available
        ][:1]
        for tid in targets:
            actions.append(
                {
                    "event_type": "update_table_facilities",
                    "payload": {"table_id": tid, "near_heater": False},
                    "reason": "Heater fault reported",
                }
            )
            replies.append(f"Marked Table {tid}'s heater as broken and re-optimising warm comfort seats.")

    # 2. Table unavailable / broken
    if is_table_down:
        for tid in table_ids:
            actions.append(
                {
                    "event_type": "set_table_availability",
                    "payload": {"table_id": tid, "available": False},
                    "reason": "Table taken offline",
                }
            )
            replies.append(f"Marked Table {tid} unavailable and reallocating affected guests cleanly.")

    # 3. Add extra table
    if is_add_table:
        cap_m = re.search(r"capacity\s*(\d+)", low)
        cap = int(cap_m.group(1)) if cap_m else 8
        actions.append(
            {
                "event_type": "add_table",
                "payload": {
                    "capacity": max(2, min(30, cap)),
                    "accessible": "accessible" in low or "wheelchair" in low,
                    "near_heater": "heater" in low or "warm" in low,
                    "draught_free": True,
                },
                "reason": "Emergency extra table",
            }
        )
        replies.append(f"Adding a new {cap}-seat table to absorb demand.")

    # 4. Guest cancellation
    if is_cancel and guest_ids:
        for gid in guest_ids:
            gname = next((g.name for g in problem.guests if g.id == gid), f"Guest #{gid}")
            actions.append(
                {
                    "event_type": "cancel_guest",
                    "payload": {"guest_id": gid},
                    "reason": "Urgent guest cancellation",
                }
            )
            replies.append(f"Cancelled {gname} (#{gid}) and freed their seat.")

    # 5. Deteriorated relation / strict conflict (2 guests)
    if is_conflict and len(guest_ids) >= 2:
        ga, gb = guest_ids[0], guest_ids[1]
        name_a = next((g.name for g in problem.guests if g.id == ga), str(ga))
        name_b = next((g.name for g in problem.guests if g.id == gb), str(gb))
        soft_only = "dislike" in low or ("avoid" in low and "strict" not in low and "cannot" not in low)
        rel_type = "strong_dislike" if soft_only else "strict_conflict"
        actions.append(
            {
                "event_type": "upsert_relationship",
                "payload": {
                    "guest_a": ga,
                    "guest_b": gb,
                    "relationship_type": rel_type,
                    "notes": "Urgent relation change via Auto Copilot",
                },
                "reason": "Urgent separation constraint",
            }
        )
        # Ensure any stale must_sit_with link is disabled first cleanly if needed
        actions.insert(
            0,
            {
                "event_type": "set_must_sit_with",
                "payload": {"guest_a": ga, "guest_b": gb, "enabled": False},
                "reason": "Clear any prior must-sit-with bond",
            },
        )
        replies.append(
            f"Updated relation between {name_a} and {name_b} -> enforcing {'strong separation' if soft_only else 'strict conflict (cannot share table)'}."
        )

    # 6. Diplomacy / Business Deal / Rishta pairing (2 guests)
    elif is_diplomacy and len(guest_ids) >= 2:
        ga, gb = guest_ids[0], guest_ids[1]
        name_a = next((g.name for g in problem.guests if g.id == ga), str(ga))
        name_b = next((g.name for g in problem.guests if g.id == gb), str(gb))
        rel_type = (
            "colleagues"
            if any(k in low for k in ("business", "deal", "corporate", "client"))
            else "immediate_family"
        )
        actions.append(
            {
                "event_type": "set_must_sit_with",
                "payload": {
                    "guest_a": ga,
                    "guest_b": gb,
                    "enabled": True,
                    "relationship_type": rel_type,
                    "weight": 15,
                    "clear_conflicts": True,
                    "notes": "High-priority diplomacy / alliance seating",
                },
                "reason": "Diplomatic / Business / Rishta seating",
            }
        )
        replies.append(
            f"Applied diplomatic pairing: {name_a} and {name_b} will be seated together cleanly."
        )

    # 7. Unexpected / walk-in guest arrival
    if is_walk_in and not is_cancel:
        count_m = re.search(r"\b(\d+)\s+(?:unexpected|walk-in|walk in|new|extra)", low)
        if count_m:
            cnt = max(1, min(20, int(count_m.group(1))))
            actions.append(
                {
                    "event_type": "add_guests",
                    "payload": {"count": cnt},
                    "reason": "Urgent walk-in arrival",
                }
            )
            replies.append(f"Accommodating {cnt} unexpected walk-in guest(s) with minimum disruption.")
        else:
            # Check for explicit custom name after "guest <Name>" or "<Name> just arrived"
            name_m = re.search(r"(?:add|walk-in|unexpected)\s+guest\s+([A-Za-z][A-Za-z\s]{1,30}?)(?:\s+(?:elderly|wheelchair|vip|from|$))", text, re.I)
            new_name = name_m.group(1).strip() if name_m else None
            if new_name and not _find_guest_candidates(new_name, problem):
                next_id = max((g.id for g in problem.guests), default=100) + 1
                actions.append(
                    {
                        "event_type": "add_guests",
                        "payload": {
                            "guests": [
                                {
                                    "id": next_id,
                                    "name": new_name,
                                    "elderly": "elderly" in low or "senior" in low,
                                    "wheelchair": "wheelchair" in low,
                                    "vip": "vip" in low,
                                    "vip_priority": 2 if "vip" in low else 0,
                                }
                            ]
                        },
                        "reason": "Named walk-in guest arrival",
                    }
                )
                replies.append(f"Added walk-in guest {new_name} (#{next_id}) and updated seating.")
            elif not guest_ids:
                actions.append(
                    {
                        "event_type": "add_guests",
                        "payload": {"count": 1},
                        "reason": "Urgent walk-in arrival",
                    }
                )
                replies.append("Accommodating 1 walk-in guest cleanly.")

    # 8. Lock / Unlock
    if (is_lock or is_unlock) and guest_ids and not is_cancel:
        lock_val = not is_unlock
        for gid in guest_ids:
            gname = next((g.name for g in problem.guests if g.id == gid), f"Guest #{gid}")
            actions.append(
                {
                    "event_type": "set_guest_lock",
                    "payload": {"guest_id": gid, "locked": lock_val},
                    "reason": "Organiser seat lock toggle",
                }
            )
            replies.append(f"{'Locked' if lock_val else 'Unlocked'} {gname} (#{gid}) in place.")

    if not actions and not ambiguities:
        replies.append(
            "I couldn't map that instruction to a guest or table change yet. Try naming the guests/tables clearly, e.g.: 'Aarav is not coming', 'Table 2 heater is broken', 'Keep Aarav and Kabir apart', or 'Seat Priya and Rohan together for business deal'."
        )

    return {
        "assistant_reply": " ".join(replies) if replies else "Clarification needed before modifying seating.",
        "ambiguities": ambiguities,
        "actions": actions,
        "provider_used": "deterministic_fallback",
    }


def _is_seat_lookup_query(text: str) -> bool:
    """Detect read-only 'who is where / where is guest X / who is at table N' questions."""
    low = text.strip().lower()
    mutation_verbs = (
        "cancel", "not coming", "won't come", "wont come", "broken", "off", "dead",
        "unavailable", "offline", "add ", "walk-in", "walk in", "arrived",
        "conflict", "apart", "separate", "together", "rishta", "business", "deal",
        "lock ", "unlock", "pin ", "unpin", "remove ", "mark ", "set ", "heater off",
        "not the same", "cannot allocate", "can't allocate", "cant allocate",
        "relation", "dislike", "avoid", "fight", "dushmani", "jhagda", "ladai",
    )
    if any(mv in low for mv in mutation_verbs):
        return False
    lookup_triggers = (
        r"\bwhere is\b", r"\bwhere's\b", r"\bwheres\b", r"\bwhere are\b",
        r"\bwhich table\b", r"\bwhat table\b", r"\bseated where\b",
        r"\bsitting where\b", r"\bseating where\b", r"\bwhich person\b",
        r"\bwho is at\b", r"\bwho sits\b", r"\bwho is sitting\b",
        r"\bwho is seated\b", r"\bguests at table\b", r"\bwho all\b",
        r"\bkahan\b", r"\bkaha\b", r"\bkidhar\b", r"\bkis table\b",
        r"\bkonse table\b", r"\bkaunse table\b", r"\bfind\b", r"\blocate\b",
        r"\bcheck seat\b", r"\bseat of\b", r"\btable of\b", r"\bpending guest",
        r"\bunseated\b", r"\bunallocated\b", r"\bshow table\b", r"\blist table\b",
        r"\bseat lookup\b",
    )
    if any(re.search(pat, low) for pat in lookup_triggers):
        return True
    return "?" in low and any(k in low for k in ("seat", "table", "sit", "elderly", "wheelchair", "family"))


def answer_seat_lookup_query(
    message: str,
    problem: SeatingProblem,
    assignments: dict[int, int] | None = None,
) -> Optional[dict[str, Any]]:
    """Answer seat-location queries directly in <5ms from active assignments (supports 2000+ guests)."""
    if not _is_seat_lookup_query(message):
        return None

    low = message.strip().lower()
    eff_assign: dict[int, int] = dict(assignments or {})
    if not eff_assign:
        for g in problem.guests:
            if not g.cancelled and g.previous_table is not None:
                eff_assign[g.id] = g.previous_table

    guest_map = {g.id: g for g in problem.guests}
    active_guests = [g for g in problem.guests if not g.cancelled]
    table_map = {t.id: t for t in problem.tables}
    by_table: dict[int, list[Any]] = {t.id: [] for t in problem.tables}
    for gid, tid in eff_assign.items():
        if gid in guest_map and not guest_map[gid].cancelled and tid in by_table:
            by_table[tid].append(guest_map[gid])
    for lst in by_table.values():
        lst.sort(key=lambda g: g.id)

    def _table_desc(tid: int) -> str:
        t = table_map.get(tid)
        if not t:
            return f"Table {tid}"
        tags: list[str] = []
        if not t.available:
            tags.append("Unavailable")
        if t.near_heater:
            tags.append("Heater")
        if t.accessible:
            tags.append("Accessible")
        occ = len(by_table.get(tid, []))
        tag_str = f" ({' · '.join(tags)}, {occ}/{t.capacity} seats)" if tags else f" ({occ}/{t.capacity} seats)"
        return f"Table {tid}{tag_str}"

    # 1. Explicit Table lookup ("Who is sitting at Table 5?")
    table_ids = _extract_table_ids(message, problem)
    if table_ids and any(k in low for k in ("who", "guest", "list", "show", "table", "at t")):
        parts: list[str] = []
        for tid in table_ids[:4]:
            seated_here = by_table.get(tid, [])
            if not seated_here:
                parts.append(f"{_table_desc(tid)}: Empty.")
            else:
                names = ", ".join(
                    f"#{g.id} {g.name}"
                    + (" [W]" if g.wheelchair else "")
                    + (" [E]" if g.elderly else "")
                    + (" [LOCK]" if g.locked else "")
                    for g in seated_here
                )
                parts.append(f"{_table_desc(tid)}: {names}")
        return {
            "assistant_reply": " | ".join(parts),
            "ambiguities": [],
            "actions": [],
            "query_only": True,
            "provider_used": "instant_lookup",
        }

    # 2. Unseated / Pending summary
    if any(k in low for k in ("unseated", "unallocated", "pending")):
        unalloc = [g for g in active_guests if g.id not in eff_assign]
        if not unalloc:
            return {
                "assistant_reply": f"All {len(active_guests)} active guests are currently seated (0 unseated).",
                "ambiguities": [],
                "actions": [],
                "query_only": True,
                "provider_used": "instant_lookup",
            }
        preview = ", ".join(
            f"#{g.id} {g.name}" + (" [W]" if g.wheelchair else " [E]" if g.elderly else "")
            for g in unalloc[:12]
        )
        more = f" (+{len(unalloc) - 12} more)" if len(unalloc) > 12 else ""
        return {
            "assistant_reply": f"{len(unalloc)}/{len(active_guests)} guests are pending/unseated: {preview}{more}.",
            "ambiguities": [],
            "actions": [],
            "query_only": True,
            "provider_used": "instant_lookup",
        }

    # 3. Search guests by ID, full name, token, or family ID across ALL active + cancelled guests
    id_hits = [int(m.group(1)) for m in re.finditer(r"(?:#|guest\s+)(\d+)", low)]
    clean_tokens = [
        tok
        for tok in re.findall(r"[a-z0-9_]+", low)
        if tok not in {
            "where", "wheres", "is", "are", "was", "sitting", "seated", "seat", "table",
            "which", "person", "guest", "guests", "who", "at", "in", "on", "of", "for",
            "the", "a", "an", "find", "locate", "check", "kahan", "kaha", "baitha", "hai",
            "family", "parivar", "all", "everyone", "someone", "show", "me", "please", "tell",
        }
        and len(tok) >= 2
    ]

    matched_guests: list[Any] = []
    seen_ids: set[int] = set()
    for gid in id_hits:
        g = guest_map.get(gid)
        if g and g.id not in seen_ids:
            seen_ids.add(g.id)
            matched_guests.append(g)

    if not matched_guests and clean_tokens:
        phrase = " ".join(clean_tokens)
        # Exact/substring match on full name or family_id
        for g in problem.guests:
            gname_l = g.name.lower()
            fid_l = (g.family_id or "").lower()
            if phrase in gname_l or (fid_l and phrase == fid_l):
                if g.id not in seen_ids:
                    seen_ids.add(g.id)
                    matched_guests.append(g)
        if not matched_guests:
            for g in problem.guests:
                g_words = set(re.findall(r"[a-z0-9_]+", g.name.lower())) | (
                    {(g.family_id or "").lower()} if g.family_id else set()
                )
                if all(tok in g_words or any(w.startswith(tok) for w in g_words) for tok in clean_tokens):
                    if g.id not in seen_ids:
                        seen_ids.add(g.id)
                        matched_guests.append(g)
                elif len(clean_tokens) > 1 and any(tok in g_words for tok in clean_tokens):
                    if g.id not in seen_ids:
                        seen_ids.add(g.id)
                        matched_guests.append(g)

    if matched_guests:
        lines: list[str] = []
        for g in matched_guests[:8]:
            if g.cancelled:
                lines.append(f"#{g.id} {g.name}: Cancelled (removed from seating).")
                continue
            tid = eff_assign.get(g.id)
            tags = [x for x in ("Elderly" if g.elderly else None, "Wheelchair" if g.wheelchair else None, "Locked" if g.locked else None) if x]
            tag_part = f" [{', '.join(tags)}]" if tags else ""
            if tid is None:
                lines.append(f"#{g.id} {g.name}{tag_part}: Pending / Unallocated.")
            else:
                mates = [m.name for m in by_table.get(tid, []) if m.id != g.id][:4]
                mate_str = f" — with {', '.join(mates)}" if mates else ""
                lines.append(f"#{g.id} {g.name}{tag_part} -> {_table_desc(tid)}{mate_str}")
        extra = f" (+{len(matched_guests) - 8} more matches — specify full name or #ID)" if len(matched_guests) > 8 else ""
        return {
            "assistant_reply": "\n".join(lines) + extra,
            "ambiguities": [],
            "actions": [],
            "query_only": True,
            "provider_used": "instant_lookup",
        }

    # 4. General "which person seated where" overview
    seated_count = sum(1 for g in active_guests if g.id in eff_assign)
    unseated_count = len(active_guests) - seated_count
    sample_tables = [t for t in problem.tables if by_table.get(t.id)][:5]
    sample_txt = "; ".join(
        f"T{t.id}: {', '.join(g.name for g in by_table[t.id][:3])}" + ("..." if len(by_table[t.id]) > 3 else "")
        for t in sample_tables
    )
    return {
        "assistant_reply": (
            f"{seated_count}/{len(active_guests)} guests seated ({unseated_count} pending). "
            f"Sample seats: {sample_txt}. Ask any name, #ID, family, or 'Table N' for exact details."
        ),
        "ambiguities": [],
        "actions": [],
        "query_only": True,
        "provider_used": "instant_lookup",
    }


def _read_dotenv_var(var_name: str) -> str:
    env_path = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
    if not os.path.exists(env_path):
        return ""
    try:
        with open(env_path, "r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                k, v = stripped.split("=", 1)
                if k.strip() == var_name:
                    return v.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def resolve_server_api_key() -> tuple[str, str]:
    """Return (api_key, provider_hint) from process env or project .env file."""
    gemini = os.environ.get("GEMINI_API_KEY", "").strip() or _read_dotenv_var("GEMINI_API_KEY")
    if gemini:
        return gemini, "gemini"
    openai = os.environ.get("OPENAI_API_KEY", "").strip() or _read_dotenv_var("OPENAI_API_KEY")
    if openai:
        return openai, "openai"
    return "", "deterministic_fallback"


def interpret_chatbot_command(
    message: str,
    problem: SeatingProblem,
    assignments: dict[int, int] | None = None,
    api_key: Optional[str] = None,
) -> dict[str, Any]:
    """Answer read-only seat lookups instantly, or parse mutations via LLM / deterministic parser."""
    # Fast <5ms path for read-only seat / guest / table / family lookup queries across all 2000+ guests
    instant_answer = answer_seat_lookup_query(message, problem, assignments)
    if instant_answer is not None:
        instant_answer["api_key_configured"] = bool((api_key or "").strip() or resolve_server_api_key()[0])
        return instant_answer

    explicit_key = (api_key or "").strip()
    if explicit_key:
        resolved_key = explicit_key
    else:
        resolved_key, _ = resolve_server_api_key()

    if not resolved_key:
        parsed = parse_command_deterministic(message, problem)
        parsed["api_key_configured"] = False
        return parsed

    # Prioritize guests & tables mentioned in the message so 2000-guest rosters never hide relevant IDs
    active_guests = [g for g in problem.guests if not g.cancelled]
    query_tokens = [tok for tok in re.findall(r"[a-z0-9_]+", message.lower()) if len(tok) >= 2]
    prioritized_guests: list[Any] = []
    seen_g: set[int] = set()
    for g in active_guests:
        g_low = g.name.lower()
        fid_low = (g.family_id or "").lower()
        if any(tok in g_low or tok == str(g.id) or (fid_low and tok in fid_low) for tok in query_tokens):
            seen_g.add(g.id)
            prioritized_guests.append(g)
    for g in active_guests:
        if len(prioritized_guests) >= 120:
            break
        if g.id not in seen_g:
            seen_g.add(g.id)
            prioritized_guests.append(g)

    roster_lines = [
        f"#{g.id} {g.name} (family={g.family_id or '-'}, table={assignments.get(g.id) if assignments else g.previous_table}, elderly={g.elderly}, wc={g.wheelchair})"
        for g in prioritized_guests[:120]
    ]
    mentioned_tids = set(_extract_table_ids(message, problem))
    prioritized_tables = [t for t in problem.tables if t.id in mentioned_tids] + [
        t for t in problem.tables if t.id not in mentioned_tids
    ]
    table_lines = [
        f"Table {t.id} (cap={t.capacity}, avail={t.available}, heater={t.near_heater}, accessible={t.accessible})"
        for t in prioritized_tables[:60]
    ]
    user_ctx = (
        f"ACTIVE GUESTS:\n" + "\n".join(roster_lines)
        + "\n\nTABLES:\n" + "\n".join(table_lines)
        + f"\n\nUSER URGENT COMMAND:\n{message}"
    )

    try:
        is_google_key = resolved_key.startswith("AIza") or resolved_key.startswith("AQ.")
        if is_google_key:
            urls = (
                [
                    f"https://aiplatform.googleapis.com/v1/publishers/google/models/gemini-2.5-flash:generateContent?key={resolved_key}",
                    f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={resolved_key}",
                ]
                if resolved_key.startswith("AQ.")
                else [
                    f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={resolved_key}",
                ]
            )
            payload = {
                "contents": [{"role": "user", "parts": [{"text": f"{SYSTEM_PROMPT}\n\n{user_ctx}"}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            }
            last_err: Optional[Exception] = None
            body = None
            with httpx.Client(timeout=12.0) as hc:
                for url in urls:
                    try:
                        resp = hc.post(url, json=payload)
                        resp.raise_for_status()
                        body = resp.json()
                        break
                    except Exception as exc:
                        last_err = exc
            if body is None:
                raise last_err or RuntimeError("Google Gemini endpoint failed")
            raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(raw_text)
            parsed["provider_used"] = "gemini"
            parsed["api_key_configured"] = True
        else:
            # OpenAI-compatible key (e.g. sk-...)
            with httpx.Client(timeout=12.0) as hc:
                resp = hc.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {resolved_key}"},
                    json={
                        "model": "gpt-4o-mini",
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": user_ctx},
                        ],
                    },
                )
                resp.raise_for_status()
                body = resp.json()
            raw_text = body["choices"][0]["message"]["content"]
            parsed = json.loads(raw_text)
            parsed["provider_used"] = "openai"
            parsed["api_key_configured"] = True

        # Guard against LLM guessing a duplicate-name guest or omitting candidate #IDs in ambiguity prompts
        _, det_ambiguities = _extract_mentions_from_text(message, problem)
        if det_ambiguities and (
            parsed.get("ambiguities")
            or any(act.get("event_type") == "cancel_guest" for act in (parsed.get("actions") or []))
        ):
            parsed["ambiguities"] = det_ambiguities
            parsed["actions"] = []
            parsed["assistant_reply"] = "Clarification needed before cancelling: " + " ".join(det_ambiguities)
        return parsed

    except Exception as exc:
        fallback = parse_command_deterministic(message, problem)
        fallback["api_key_configured"] = True
        fallback["llm_fallback_note"] = f"LLM unavailable ({type(exc).__name__}); executed deterministic parser."
        return fallback
