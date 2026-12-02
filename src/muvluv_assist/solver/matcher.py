"""Owned-Roster Counter-Team Optimizer."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from muvluv_assist.data.master_db import MasterDB
from muvluv_assist.solver.analyzer import StageThreatReport
from muvluv_assist.solver.roster import RosterEntry, UnitStats, character_display_name, compute_unit_stats

# 5-way wheel: Aggressive(1) > Smart(2) > Shy(3) > Cute(4) > Comical(5) > Aggressive(1)
_ADVANTAGE_NEXT: dict[int, int] = {1: 2, 2: 3, 3: 4, 4: 5, 5: 1}


@dataclass(frozen=True)
class CandidateUnit:
    """Eligible unit with computed stats for team scoring."""

    character_id: int
    name: str
    attribute: int
    role: int
    position_type: int
    owned: bool
    level: int
    rarity: int
    stats: UnitStats


@dataclass(frozen=True)
class TeamRecommendation:
    """A scored 6-slot (Front 0..2, Back 3..5) formation recommendation."""

    slots: tuple[CandidateUnit | None, ...]
    score: float
    party_bonuses: tuple[str, ...]
    counters_summary: str
    warnings: tuple[str, ...] = ()


def compute_party_bonus_score(units: list[CandidateUnit]) -> tuple[float, tuple[str, ...]]:
    """Evaluate standard `3`, `3+2`, `4`, `5` attribute bonuses + stackable `Clever` `1+..5+`."""
    counts = Counter(u.attribute for u in units)
    clever_count = counts.pop(6, 0)
    bonuses: list[str] = []
    mult_score = 0.0

    non_clever = sorted(counts.values(), reverse=True)
    if non_clever:
        top = non_clever[0]
        second = non_clever[1] if len(non_clever) > 1 else 0
        if top >= 5:
            bonuses.append("5 Same-Attr (+25% ATK/HP)")
            mult_score += 250.0
        elif top == 4:
            bonuses.append("4 Same-Attr (+15% ATK/HP)")
            mult_score += 150.0
        elif top == 3 and second >= 2:
            bonuses.append("3+2 Attr (+15% ATK/HP)")
            mult_score += 150.0
        elif top == 3:
            bonuses.append("3 Same-Attr (+10% ATK/HP)")
            mult_score += 100.0

    if clever_count >= 1:
        def_pct = min(5, clever_count) * 30
        bonuses.append(f"Clever {clever_count}+ (+{def_pct}% DEF)")
        mult_score += def_pct * 2.5

    return mult_score, tuple(bonuses)


def _attr_multiplier(ally_attr: int, enemy_attrs: list[int]) -> float:
    if not enemy_attrs or ally_attr == 6:
        return 1.0
    total = 0.0
    for ea in enemy_attrs:
        if _ADVANTAGE_NEXT.get(ally_attr) == ea:
            total += 1.25
        elif _ADVANTAGE_NEXT.get(ea) == ally_attr:
            total += 0.80
        else:
            total += 1.0
    return total / len(enemy_attrs)


def _assign_slots(
    team: list[CandidateUnit],
    report: StageThreatReport,
) -> tuple[tuple[CandidateUnit | None, ...], float]:
    """Assign up to 5 units to 6 slots (0..2 Front, 3..5 Back) maximizing survival & role fit."""
    front_tanks = [u for u in team if u.role == 3 or u.position_type == 1]
    back_units = [u for u in team if u not in front_tanks]

    slots: list[CandidateUnit | None] = [None] * 6
    front_order = [1, 0, 2]
    back_order = [4, 3, 5]

    for u in front_tanks:
        placed = False
        for s in front_order:
            if slots[s] is None:
                slots[s] = u
                placed = True
                break
        if not placed:
            for s in back_order:
                if slots[s] is None:
                    slots[s] = u
                    break

    for u in back_units:
        placed = False
        for s in back_order:
            if slots[s] is None:
                slots[s] = u
                placed = True
                break
        if not placed:
            for s in front_order:
                if slots[s] is None:
                    slots[s] = u
                    break

    pos_score = 0.0
    backline_threat = report.threat_counts.get("BackLine", 0)
    for idx, u in enumerate(slots):
        if u is None:
            continue
        is_front = idx < 3
        if u.role == 3 and is_front:
            pos_score += 80.0
        elif u.role in (1, 2) and not is_front:
            pos_score += 40.0 - backline_threat * 5.0
        if u.position_type in (1, 3) and is_front:
            pos_score += 20.0
        elif u.position_type in (2, 3) and not is_front:
            pos_score += 20.0

    return tuple(slots), pos_score


def recommend_teams(
    db: MasterDB,
    roster: dict[int, RosterEntry],
    report: StageThreatReport,
    include_unowned: bool = False,
    top_k: int = 3,
) -> list[TeamRecommendation]:
    """Return top `top_k` 6-slot counter-team recommendations for `report`."""
    base_by_id = db.by_id("CharacterBaseMaster")
    enemies = [s for s in report.slots if s is not None]
    enemy_attrs = [e.attribute for e in enemies]

    candidates: list[CandidateUnit] = []
    for crow in db.tables.get("CharacterMaster", []):
        cid = int(crow["Id"])
        entry = roster.get(cid, RosterEntry(character_id=cid))
        if not include_unowned and not entry.owned:
            continue
        attr = int(crow.get("Attribute") or 0)
        if report.required_attribute and attr != report.required_attribute:
            continue
        stats = compute_unit_stats(crow, entry.level, entry.rarity, db)
        candidates.append(
            CandidateUnit(
                character_id=cid,
                name=character_display_name(crow, base_by_id),
                attribute=attr,
                role=int(crow.get("RoleType") or 0),
                position_type=int(crow.get("PositionType") or 3),
                owned=entry.owned,
                level=entry.level,
                rarity=entry.rarity,
                stats=stats,
            )
        )

    warnings: list[str] = []
    if len(candidates) == 0:
        req_name = report.required_attribute_name
        return [
            TeamRecommendation(
                slots=(None,) * 6,
                score=0.0,
                party_bonuses=(),
                counters_summary="No eligible units",
                warnings=(f"0 owned units match stage requirement ({req_name}).",),
            )
        ]

    # Pre-rank top 12 candidates by individual effectiveness to keep combinations fast
    def _unit_power(u: CandidateUnit) -> float:
        am = _attr_multiplier(u.attribute, enemy_attrs)
        spd_bonus = 30.0 if u.stats.spd >= report.avg_enemy_spd else 0.0
        return (u.stats.atk * 1.4 + u.stats.hp * 0.15 + u.stats.defense * 0.8) * am + spd_bonus

    ranked = sorted(candidates, key=_unit_power, reverse=True)[:12]
    team_size = min(5, len(ranked))
    if team_size < 5:
        warnings.append(
            f"Only {team_size}/5 eligible owned units for {report.required_attribute_name}; "
            f"{5 - team_size} slot(s) left empty."
        )

    scored: list[TeamRecommendation] = []
    for combo in combinations(ranked, team_size):
        team = list(combo)
        bonus_score, bonuses = compute_party_bonus_score(team)
        slots, pos_score = _assign_slots(team, report)
        power_score = sum(_unit_power(u) for u in team)
        has_support = any(u.role in (4, 5) for u in team)
        role_bonus = 40.0 if has_support else 0.0
        total = power_score + bonus_score + pos_score + role_bonus

        adv_count = sum(1 for u in team if _attr_multiplier(u.attribute, enemy_attrs) > 1.05)
        scored.append(
            TeamRecommendation(
                slots=slots,
                score=round(total, 1),
                party_bonuses=bonuses,
                counters_summary=f"{adv_count}/{len(team)} units have attribute advantage",
                warnings=tuple(warnings),
            )
        )

    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[:top_k]
