"""Unit tests for the offline MasterDB, Owned-Roster, Threat Analyzer, and Counter-Team Solver."""

from __future__ import annotations

from pathlib import Path

from muvluv_assist.data.master_db import MasterDB
from muvluv_assist.solver.analyzer import analyze_simulation_stage
from muvluv_assist.solver.matcher import CandidateUnit, compute_party_bonus_score, recommend_teams
from muvluv_assist.solver.roster import RosterEntry, UnitStats, compute_unit_stats, load_roster, save_roster


def _synthetic_db() -> MasterDB:
    chars = [
        {"Id": 1, "CharacterBaseMasterId": 101, "Name": "TankA", "Attribute": 1, "RoleType": 3, "PositionType": 1, "DefaultRarity": 5, "MinHp": 1000, "MaxHp": 5000, "BonusHpPerLevel": 10, "MinAttack": 100, "MaxAttack": 500, "BonusAttackPerLevel": 2, "MinDefense": 200, "MaxDefense": 800, "BonusDefensePerLevel": 3, "MinSpeed": 100, "MaxSpeed": 120, "BonusSpeedPerLevel": 0},
        {"Id": 2, "CharacterBaseMasterId": 102, "Name": "DpsA", "Attribute": 1, "RoleType": 1, "PositionType": 2, "DefaultRarity": 5, "MinHp": 800, "MaxHp": 3000, "BonusHpPerLevel": 5, "MinAttack": 300, "MaxAttack": 1500, "BonusAttackPerLevel": 5, "MinDefense": 100, "MaxDefense": 400, "BonusDefensePerLevel": 1, "MinSpeed": 130, "MaxSpeed": 160, "BonusSpeedPerLevel": 0},
        {"Id": 3, "CharacterBaseMasterId": 103, "Name": "SupA", "Attribute": 1, "RoleType": 4, "PositionType": 2, "DefaultRarity": 5, "MinHp": 900, "MaxHp": 3500, "BonusHpPerLevel": 5, "MinAttack": 150, "MaxAttack": 600, "BonusAttackPerLevel": 2, "MinDefense": 120, "MaxDefense": 450, "BonusDefensePerLevel": 1, "MinSpeed": 140, "MaxSpeed": 170, "BonusSpeedPerLevel": 0},
        {"Id": 4, "CharacterBaseMasterId": 104, "Name": "DpsB", "Attribute": 2, "RoleType": 2, "PositionType": 2, "DefaultRarity": 5, "MinHp": 800, "MaxHp": 3000, "BonusHpPerLevel": 5, "MinAttack": 280, "MaxAttack": 1400, "BonusAttackPerLevel": 5, "MinDefense": 100, "MaxDefense": 400, "BonusDefensePerLevel": 1, "MinSpeed": 120, "MaxSpeed": 150, "BonusSpeedPerLevel": 0},
        {"Id": 5, "CharacterBaseMasterId": 105, "Name": "CleverU", "Attribute": 6, "RoleType": 3, "PositionType": 1, "DefaultRarity": 7, "MinHp": 1200, "MaxHp": 6000, "BonusHpPerLevel": 12, "MinAttack": 120, "MaxAttack": 600, "BonusAttackPerLevel": 2, "MinDefense": 250, "MaxDefense": 1000, "BonusDefensePerLevel": 4, "MinSpeed": 110, "MaxSpeed": 130, "BonusSpeedPerLevel": 0},
        {"Id": 6, "CharacterBaseMasterId": 106, "Name": "UnownedGod", "Attribute": 1, "RoleType": 1, "PositionType": 2, "DefaultRarity": 9, "MinHp": 2000, "MaxHp": 9999, "BonusHpPerLevel": 50, "MinAttack": 999, "MaxAttack": 9999, "BonusAttackPerLevel": 50, "MinDefense": 500, "MaxDefense": 2000, "BonusDefensePerLevel": 10, "MinSpeed": 200, "MaxSpeed": 300, "BonusSpeedPerLevel": 0},
    ]
    bases = [{"Id": 100 + i, "Name": f"Pilot{i}"} for i in range(1, 7)]
    return MasterDB(
        tables={
            "CharacterMaster": chars,
            "CharacterBaseMaster": bases,
            "CharacterStatusLerpAmountMaster": [{"Level": 1, "Amount": 0.0}, {"Level": 100, "Amount": 1.0}],
            "CharacterRarityStatusMaster": [{"Rarity": 5, "HpRate": 1.0, "AttackRate": 1.0, "DefenseRate": 1.0, "SpeedRate": 1.0}, {"Rarity": 9, "HpRate": 1.5, "AttackRate": 1.5, "DefenseRate": 1.5, "SpeedRate": 1.0}],
            "SimulationMaster": [{"Id": 1, "Attribute": 0, "LocationMasterId": 10}, {"Id": 2, "Attribute": 1, "LocationMasterId": 20}],
            "LocationNodeMaster": [{"Id": 1, "LocationMasterId": 10, "QuestMasterId": 1001}, {"Id": 2, "LocationMasterId": 20, "QuestMasterId": 1002}],
            "QuestMaster": [{"Id": 1001, "EnemyPartyMasterId": 501}, {"Id": 1002, "EnemyPartyMasterId": 501}],
            "EnemyPartyMaster": [{"Id": 501, "FrontLeftEnemyMasterId": 901, "BackCenterEnemyMasterId": 902}],
            "EnemyMaster": [
                {"Id": 901, "Name": "BETA Front", "Attribute": 2, "RoleType": 3, "Hp": 5000, "Attack": 300, "Defense": 200, "Speed": 100, "IsBoss": False},
                {"Id": 902, "Name": "BETA Boss", "Attribute": 2, "RoleType": 1, "Hp": 15000, "Attack": 700, "Defense": 300, "Speed": 120, "IsBoss": True},
            ],
            "EnemySkillMaster": [{"EnemyMasterId": 902, "SkillMasterId": 801}],
            "SkillMaster": [{"Id": 801, "DisplaySkillRangeTargets": 8}],  # BackLine threat
        },
        enums={},
    )


def test_roster_defaults_owned_false_and_round_trips(tmp_path: Path):
    db = _synthetic_db()
    rpath = tmp_path / "roster.yaml"
    roster = load_roster(rpath, db)
    assert len(roster) == 6
    assert all(e.owned is False for e in roster.values())

    roster[1].owned = True
    roster[1].level = 100
    save_roster(roster, rpath)
    reloaded = load_roster(rpath, db)
    assert reloaded[1].owned is True
    assert reloaded[1].level == 100
    assert reloaded[6].owned is False


def test_stat_scaling_uses_lerp_and_rarity():
    db = _synthetic_db()
    crow = db.tables["CharacterMaster"][0]
    s1 = compute_unit_stats(crow, level=1, rarity=5, db=db)
    s100 = compute_unit_stats(crow, level=100, rarity=9, db=db)
    assert s1.hp == 1000
    assert s100.hp > s1.hp * 5


def test_owned_only_filter_and_partial_team_warning(tmp_path: Path):
    db = _synthetic_db()
    roster = load_roster(tmp_path / "roster.yaml", db)
    for cid in (1, 2, 3):
        roster[cid].owned = True
        roster[cid].level = 50

    report = analyze_simulation_stage(db, tower_attribute=1, stage_num=1)  # Aggressive only
    recs = recommend_teams(db, roster, report, include_unowned=False, top_k=3)
    assert len(recs) == 1
    chosen_ids = {u.character_id for u in recs[0].slots if u is not None}
    assert 6 not in chosen_ids  # UnownedGod excluded
    assert chosen_ids == {1, 2, 3}
    assert recs[0].warnings and "3/5" in recs[0].warnings[0]

    # Tank placed in Front (0..2)
    assert any(recs[0].slots[i] and recs[0].slots[i].character_id == 1 for i in range(3))


def test_party_bonus_combinations():
    def _u(cid: int, attr: int) -> CandidateUnit:
        return CandidateUnit(cid, f"U{cid}", attr, 1, 1, True, 50, 5, UnitStats(1000, 100, 100, 100))

    _, b3 = compute_party_bonus_score([_u(1, 1), _u(2, 1), _u(3, 1), _u(4, 2), _u(5, 3)])
    assert any("3 Same-Attr" in b for b in b3)

    _, b32 = compute_party_bonus_score([_u(1, 1), _u(2, 1), _u(3, 1), _u(4, 2), _u(5, 2)])
    assert any("3+2 Attr" in b for b in b32)

    _, b4 = compute_party_bonus_score([_u(1, 1), _u(2, 1), _u(3, 1), _u(4, 1), _u(5, 2)])
    assert any("4 Same-Attr" in b for b in b4)

    _, b5_clever = compute_party_bonus_score([_u(1, 1), _u(2, 1), _u(3, 1), _u(4, 1), _u(5, 6)])
    assert any("Clever 1+" in b and "+30% DEF" in b for b in b5_clever)


def test_sync_roster_from_bridge_updates_owned_and_unowned(tmp_path: Path):
    from muvluv_assist.solver.roster import sync_roster_from_bridge

    db = _synthetic_db()
    rpath = tmp_path / "roster.yaml"
    roster = load_roster(rpath, db)
    roster[4].owned = True  # previously owned

    count = sync_roster_from_bridge(
        roster,
        [{"character_id": 1, "level": 80, "rarity": 7}, {"character_id": 2, "level": 90, "rarity": 9}],
        rpath,
    )
    assert count == 2
    assert roster[1].owned is True and roster[1].level == 80 and roster[1].rarity == 7
    assert roster[2].owned is True and roster[2].level == 90 and roster[2].rarity == 9
    assert roster[4].owned is False  # unmarked when absent from bridge payload
