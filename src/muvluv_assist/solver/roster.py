"""Strict owned-roster model and level/rarity stat scaling."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from muvluv_assist.data.master_db import MasterDB


@dataclass
class RosterEntry:
    """Persistent user-owned state for a single `CharacterMaster.Id`."""

    character_id: int
    owned: bool = False
    level: int = 1
    rarity: int = 1


@dataclass(frozen=True)
class UnitStats:
    """Computed combat stats at a given `(level, rarity)`."""

    hp: int
    atk: int
    defense: int
    spd: int


def character_display_name(char_row: dict[str, Any], base_by_id: dict[int, dict[str, Any]]) -> str:
    """Return `<Pilot Name> — <Variant Name>` for a `CharacterMaster` row."""
    base_id = char_row.get("CharacterBaseMasterId")
    base_row = base_by_id.get(int(base_id)) if base_id is not None else None
    pilot = str(base_row.get("Name", "")).strip() if base_row else ""
    variant = str(char_row.get("Name", "")).strip()
    if pilot and variant and pilot != variant:
        return f"{pilot} — {variant}"
    return variant or pilot or f"Unit #{char_row.get('Id', '?')}"


def _lerp_ratio(level: int, db: MasterDB) -> float:
    lerps = db.tables.get("CharacterStatusLerpAmountMaster", [])
    if not lerps:
        return max(0.0, min(1.0, (level - 1) / 99.0))
    best_t = 0.0
    for row in lerps:
        lv = int(row.get("Level") or row.get("Id") or 0)
        if lv == level:
            return float(row.get("Amount") or row.get("LerpAmount") or row.get("Ratio") or 0.0)
        if lv < level:
            best_t = float(row.get("Amount") or row.get("LerpAmount") or row.get("Ratio") or best_t)
    return best_t


def _rarity_bonus(rarity: int, db: MasterDB) -> tuple[float, float, float, float]:
    for row in db.tables.get("CharacterRarityStatusMaster", []):
        r = int(row.get("Rarity") or row.get("CharacterRarity") or row.get("Id") or 0)
        if r == rarity:
            hp_m = float(row.get("HpRate") or row.get("HpMultiplier") or 1.0)
            atk_m = float(row.get("AttackRate") or row.get("AtkRate") or 1.0)
            def_m = float(row.get("DefenseRate") or row.get("DefRate") or 1.0)
            spd_m = float(row.get("SpeedRate") or row.get("SpdRate") or 1.0)
            return (hp_m, atk_m, def_m, spd_m)
    # Fallback gentle scaling per rarity tier above Default
    mult = 1.0 + max(0, rarity - 1) * 0.04
    return (mult, mult, mult, 1.0)


def compute_unit_stats(
    char_row: dict[str, Any],
    level: int,
    rarity: int,
    db: MasterDB,
) -> UnitStats:
    """Compute `(hp, atk, defense, spd)` at `(level, rarity)` using MasterDB tables."""
    lv = max(1, int(level))
    t = _lerp_ratio(lv, db)
    hp_m, atk_m, def_m, spd_m = _rarity_bonus(int(rarity), db)

    def _stat(min_k: str, max_k: str, bonus_k: str, mult: float) -> int:
        mn = float(char_row.get(min_k) or 0)
        mx = float(char_row.get(max_k) or mn)
        b_lv = float(char_row.get(bonus_k) or 0)
        base_val = mn + (mx - mn) * t + b_lv * max(0, lv - 1)
        return max(1, int(round(base_val * mult)))

    return UnitStats(
        hp=_stat("MinHp", "MaxHp", "BonusHpPerLevel", hp_m),
        atk=_stat("MinAttack", "MaxAttack", "BonusAttackPerLevel", atk_m),
        defense=_stat("MinDefense", "MaxDefense", "BonusDefensePerLevel", def_m),
        spd=_stat("MinSpeed", "MaxSpeed", "BonusSpeedPerLevel", spd_m),
    )


def load_roster(path: Path, db: MasterDB | None = None) -> dict[int, RosterEntry]:
    """Load `roster.yaml`, merging any newly released units from `db` with `owned=False`."""
    entries: dict[int, RosterEntry] = {}
    if path.is_file():
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for cid_raw, item in (raw.get("units") or {}).items():
            cid = int(cid_raw)
            entries[cid] = RosterEntry(
                character_id=cid,
                owned=bool(item.get("owned", False)),
                level=max(1, int(item.get("level", 1))),
                rarity=max(1, int(item.get("rarity", 1))),
            )

    if db is not None:
        for row in db.tables.get("CharacterMaster", []):
            cid = int(row["Id"])
            if cid not in entries:
                entries[cid] = RosterEntry(
                    character_id=cid,
                    owned=False,
                    level=1,
                    rarity=int(row.get("DefaultRarity") or 1),
                )
    return entries


def save_roster(entries: dict[int, RosterEntry], path: Path) -> None:
    """Persist `entries` to `roster.yaml`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "units": {
            int(cid): {
                "owned": bool(e.owned),
                "level": int(e.level),
                "rarity": int(e.rarity),
            }
            for cid, e in sorted(entries.items())
        }
    }
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def sync_roster_from_bridge(
    roster: dict[int, RosterEntry],
    bridge_characters: list[dict[str, Any]],
    path: Path | None = None,
) -> int:
    """Sync `roster` from `GET /roster` payload: mark returned units owned, others unowned."""
    for entry in roster.values():
        entry.owned = False

    owned_count = 0
    for item in bridge_characters:
        cid = int(item["character_id"])
        lv = max(1, int(item.get("level", 1)))
        rar = max(1, int(item.get("rarity", 1)))
        if cid in roster:
            roster[cid].owned = True
            roster[cid].level = lv
            roster[cid].rarity = rar
        else:
            roster[cid] = RosterEntry(character_id=cid, owned=True, level=lv, rarity=rar)
        owned_count += 1

    if path is not None:
        save_roster(roster, path)
    return owned_count
