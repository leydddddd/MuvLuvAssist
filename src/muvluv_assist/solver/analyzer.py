"""Stage Threat Analyzer: resolves Simulation/Quest/EnemyParty into a 6-slot threat report."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from muvluv_assist.data.master_db import MasterDB

_RANGE_FLAG_TAGS: tuple[tuple[int, str], ...] = (
    (2, "AllPawns"),
    (4, "FrontLine"),
    (8, "BackLine"),
    (32, "LeftColumn"),
    (64, "CenterColumn"),
    (16, "RightColumn"),
)

_ATTR_NAMES: dict[int, str] = {
    0: "All",
    1: "Aggressive",
    2: "Smart",
    3: "Shy",
    4: "Cute",
    5: "Comical",
    6: "Clever",
}

_ROLE_NAMES: dict[int, str] = {
    0: "Unknown",
    1: "PhysicalAttacker",
    2: "IntelligenceAttacker",
    3: "Tank",
    4: "Support",
    5: "Control",
}


@dataclass(frozen=True)
class EnemySlotInfo:
    """Single enemy slot (0..2 = Front, 3..5 = Back) in a 6-slot formation."""

    slot: int
    enemy_id: int
    name: str
    attribute: int
    attribute_name: str
    role: int
    role_name: str
    is_boss: bool
    hp: int
    atk: int
    defense: int
    spd: int
    threat_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class StageThreatReport:
    """6-slot enemy formation and aggregated lane/column threat summary."""

    stage_label: str
    quest_id: int | None
    enemy_party_id: int
    required_attribute: int | None
    required_attribute_name: str
    slots: tuple[EnemySlotInfo | None, ...]
    threat_counts: dict[str, int] = field(default_factory=dict)
    avg_enemy_spd: float = 0.0


def _extract_skill_threat_tags(
    enemy_id: int,
    enemy_skills_by_enemy: dict[int, list[dict[str, Any]]],
    skills_by_id: dict[int, dict[str, Any]],
) -> tuple[str, ...]:
    tags: list[str] = []
    for link in enemy_skills_by_enemy.get(enemy_id, []):
        sid = link.get("SkillMasterId") or link.get("SkillId")
        if sid is None:
            continue
        sk = skills_by_id.get(int(sid))
        if not sk:
            continue
        rflags = int(sk.get("DisplaySkillRangeTargets") or sk.get("RangeTargets") or 0)
        for bit, label in _RANGE_FLAG_TAGS:
            if (rflags & bit) and label not in tags:
                tags.append(label)
    return tuple(tags)


def analyze_enemy_party(
    db: MasterDB,
    enemy_party_id: int,
    stage_label: str = "",
    quest_id: int | None = None,
    required_attribute: int | None = None,
) -> StageThreatReport:
    """Build a `StageThreatReport` for `enemy_party_id`."""
    parties = db.by_id("EnemyPartyMaster")
    party = parties.get(int(enemy_party_id))
    if not party:
        raise KeyError(f"EnemyPartyMaster Id={enemy_party_id} not found")

    enemies = db.by_id("EnemyMaster")
    skills = db.by_id("SkillMaster")
    enemy_skills_by_enemy: dict[int, list[dict[str, Any]]] = {}
    for row in db.tables.get("EnemySkillMaster", []):
        eid = row.get("EnemyMasterId")
        if eid is not None:
            enemy_skills_by_enemy.setdefault(int(eid), []).append(row)

    slot_keys = (
        "FrontLeftEnemyMasterId",
        "FrontCenterEnemyMasterId",
        "FrontRightEnemyMasterId",
        "BackLeftEnemyMasterId",
        "BackCenterEnemyMasterId",
        "BackRightEnemyMasterId",
    )
    alt_keys = ("EnemyMasterId1", "EnemyMasterId2", "EnemyMasterId3", "EnemyMasterId4", "EnemyMasterId5", "EnemyMasterId6")

    slots: list[EnemySlotInfo | None] = []
    threat_counts: dict[str, int] = {}
    spds: list[int] = []

    for idx in range(6):
        eid_raw = party.get(slot_keys[idx])
        if eid_raw is None:
            eid_raw = party.get(alt_keys[idx])
        if not eid_raw:
            slots.append(None)
            continue
        erow = enemies.get(int(eid_raw))
        if not erow:
            slots.append(None)
            continue
        attr = int(erow.get("Attribute") or 0)
        role = int(erow.get("RoleType") or 0)
        spd = int(erow.get("Speed") or erow.get("Spd") or 100)
        spds.append(spd)
        tags = _extract_skill_threat_tags(int(eid_raw), enemy_skills_by_enemy, skills)
        for t in tags:
            threat_counts[t] = threat_counts.get(t, 0) + 1
        slots.append(
            EnemySlotInfo(
                slot=idx,
                enemy_id=int(eid_raw),
                name=str(erow.get("Name") or f"Enemy #{eid_raw}"),
                attribute=attr,
                attribute_name=_ATTR_NAMES.get(attr, str(attr)),
                role=role,
                role_name=_ROLE_NAMES.get(role, str(role)),
                is_boss=bool(erow.get("IsBoss") or False),
                hp=int(erow.get("Hp") or 1000),
                atk=int(erow.get("Attack") or 100),
                defense=int(erow.get("Defense") or 50),
                spd=spd,
                threat_tags=tags,
            )
        )

    req_attr = int(required_attribute) if required_attribute else None
    return StageThreatReport(
        stage_label=stage_label or f"EnemyParty #{enemy_party_id}",
        quest_id=quest_id,
        enemy_party_id=int(enemy_party_id),
        required_attribute=req_attr,
        required_attribute_name=_ATTR_NAMES.get(req_attr or 0, "All"),
        slots=tuple(slots),
        threat_counts=threat_counts,
        avg_enemy_spd=(sum(spds) / len(spds)) if spds else 0.0,
    )


def analyze_simulation_stage(
    db: MasterDB,
    tower_attribute: int | None,
    stage_num: int,
) -> StageThreatReport:
    """Resolve `SimulationMaster` -> `LocationNodeMaster` -> `QuestMaster` -> `EnemyPartyMaster`."""
    sims = db.tables.get("SimulationMaster", [])
    target_sim = None
    for s in sims:
        s_attr = s.get("Attribute")
        if (tower_attribute or 0) == (int(s_attr) if s_attr is not None else 0):
            target_sim = s
            break
    if target_sim is None and sims:
        target_sim = sims[0]
    if target_sim is None:
        raise KeyError("No SimulationMaster entries found in MasterDB")

    loc_id = target_sim.get("LocationMasterId")
    nodes = [
        n for n in db.tables.get("LocationNodeMaster", [])
        if loc_id is None or n.get("LocationMasterId") == loc_id
    ]
    nodes.sort(key=lambda n: int(n.get("Id") or 0))
    if stage_num < 1 or stage_num > len(nodes):
        raise KeyError(f"Simulation stage {stage_num} out of range (1..{len(nodes)})")

    node = nodes[stage_num - 1]
    quest_id = int(node.get("QuestMasterId") or 0)
    quest = db.by_id("QuestMaster").get(quest_id)
    if not quest:
        raise KeyError(f"QuestMaster Id={quest_id} not found for stage {stage_num}")

    party_id = int(quest.get("EnemyPartyMasterId") or 0)
    tower_name = _ATTR_NAMES.get(int(tower_attribute or 0), "All")
    return analyze_enemy_party(
        db,
        enemy_party_id=party_id,
        stage_label=f"{tower_name} Simulation Stage {stage_num}",
        quest_id=quest_id,
        required_attribute=int(tower_attribute) if tower_attribute else None,
    )
