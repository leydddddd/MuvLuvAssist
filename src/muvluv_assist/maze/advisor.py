"""Offline Smart Maze Relic & Tune-Up Advisor (Milestone 2)."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from muvluv_assist.data.master_db import MasterDB
from muvluv_assist.solver.roster import RosterEntry

_COLOR_TAG_RE = re.compile(r"<[^>]+>")
_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")

# (tag, regex, (balanced_w, offense_w, survival_w))
_EFFECT_RULES: tuple[tuple[str, re.Pattern[str], tuple[float, float, float]], ...] = (
    ("atk", re.compile(r"\b(?:atk|attack|damage dealt|final damage|skill damage)\b", re.I), (28.0, 38.0, 14.0)),
    ("crit", re.compile(r"\b(?:crit|critical)\b", re.I), (26.0, 36.0, 10.0)),
    ("speed", re.compile(r"\b(?:speed|action speed|spd|haste)\b", re.I), (24.0, 30.0, 16.0)),
    ("energy", re.compile(r"\b(?:energy|ex gauge|sp|cooldown|charge)\b", re.I), (22.0, 26.0, 18.0)),
    ("heal", re.compile(r"\b(?:heal|recover|restore|hp|lifesteal|drain)\b", re.I), (18.0, 8.0, 34.0)),
    ("shield", re.compile(r"\b(?:shield|barrier|invincible|revive|immortal)\b", re.I), (20.0, 10.0, 36.0)),
    ("def", re.compile(r"\b(?:def|defense|damage taken|damage reduction|resist)\b", re.I), (14.0, 6.0, 28.0)),
    ("ally_all", re.compile(r"\b(?:all allies|entire squad|party)\b", re.I), (12.0, 12.0, 12.0)),
)

_STRATEGY_INDEX: dict[str, int] = {"balanced": 0, "offense": 1, "survival": 2}
_TYPE_TO_GEAR_PREFIX: dict[int, str] = {
    1: "Physical Type",
    2: "EN Type",
    3: "Agile Type",
}


@dataclass(frozen=True)
class RelicScore:
    """Scored Maze relic entry from ``MazeRelicMaster``."""

    relic_id: int
    name: str
    description: str
    rarity: int
    score: float
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TuneUpRecommendation:
    """Recommended Tune-up rule entry tailored to the player's roster."""

    tab: str
    target: str
    reason: str
    priority_rank: int


def strip_rich_text(text: str) -> str:
    """Remove Unity rich-text tags like ``<color=#27D327>``."""
    return _COLOR_TAG_RE.sub("", text or "").strip()


def score_relic_text(
    title: str,
    body: str,
    *,
    rarity: int = 2,
    strategy: str = "balanced",
) -> tuple[float, list[str]]:
    """Score a relic from its title + description text and rarity."""
    clean = strip_rich_text(f"{title} {body}")
    if not clean:
        return (0.0, [])

    strat_idx = _STRATEGY_INDEX.get(strategy.lower(), 0)
    score = max(0, int(rarity)) * 12.0
    tags: list[str] = []

    for tag, pattern, weights in _EFFECT_RULES:
        if pattern.search(clean):
            score += weights[strat_idx]
            tags.append(tag)

    # Reward larger numeric % bonuses (capped so extreme wording doesn't swamp weights)
    pct_values = [float(m.group(1)) for m in _PCT_RE.finditer(clean)]
    if pct_values:
        score += min(30.0, max(pct_values) * 0.6)

    return (round(score, 2), tags)


def _pick_localized_text(mapping: Any) -> str:
    if isinstance(mapping, str):
        return mapping
    if not isinstance(mapping, dict) or not mapping:
        return ""
    # Prefer highest tier/rarity key for description or key "2" (EN) when present
    for pref in ("3", "2", "1", 3, 2, 1):
        if pref in mapping and isinstance(mapping[pref], str) and mapping[pref].strip():
            return mapping[pref].strip()
    for val in mapping.values():
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def recommend_relic_priority(
    db: MasterDB,
    *,
    strategy: str = "balanced",
    limit: int = 40,
) -> list[RelicScore]:
    """Rank all ``MazeRelicMaster`` entries and return the top ``limit`` unique relics."""
    rows = db.tables.get("MazeRelicMaster", [])
    best_by_name: dict[str, RelicScore] = {}

    for row in rows:
        if not isinstance(row, dict):
            continue
        name = strip_rich_text(_pick_localized_text(row.get("Names")))
        if not name:
            continue
        desc = strip_rich_text(_pick_localized_text(row.get("Descriptions")))
        rarity = int(row.get("MaxRarity") or row.get("Rarity") or 2)
        score, tags = score_relic_text(name, desc, rarity=rarity, strategy=strategy)
        entry = RelicScore(
            relic_id=int(row.get("Id", 0) or 0),
            name=name,
            description=desc,
            rarity=rarity,
            score=score,
            tags=tags,
        )
        prev = best_by_name.get(name.lower())
        if prev is None or entry.score > prev.score:
            best_by_name[name.lower()] = entry

    ranked = sorted(
        best_by_name.values(),
        key=lambda r: (-r.score, -r.rarity, r.name.lower()),
    )
    return ranked[: max(1, int(limit))]


def recommend_tuneup_priority(
    db: MasterDB | None = None,
    roster: dict[int, RosterEntry] | None = None,
    *,
    strategy: str = "balanced",
) -> list[TuneUpRecommendation]:
    """Generate a smart Tune-up priority order based on owned roster unit types."""
    type_counts: dict[int, int] = {1: 0, 2: 0, 3: 0}
    if db is not None and roster:
        chars_by_id = {
            int(c["Id"]): c
            for c in db.tables.get("CharacterMaster", [])
            if isinstance(c, dict) and "Id" in c
        }
        for cid, entry in roster.items():
            if not entry.owned:
                continue
            row = chars_by_id.get(int(cid))
            if row is None:
                continue
            ctype = int(row.get("Type", 0) or 0)
            if ctype in type_counts:
                # Weight by unit level so main squad drives Type Gear priority
                type_counts[ctype] += max(1, int(entry.level))

    ordered_types = sorted(type_counts.keys(), key=lambda t: (-type_counts[t], t))

    recs: list[TuneUpRecommendation] = [
        TuneUpRecommendation("Daily", "Daily", "High-value daily capped upgrades", 1),
        TuneUpRecommendation("Mining", "Mining", "Increases passive Ore income per run", 2),
    ]

    gear_parts = (
        ("Actuator", "Jet Engine", "Battery", "Sensor")
        if strategy.lower() == "offense"
        else ("Battery", "Sensor", "Actuator", "Jet Engine")
        if strategy.lower() == "survival"
        else ("Actuator", "Battery", "Jet Engine", "Sensor")
    )

    rank = 3
    for ctype in ordered_types:
        prefix = _TYPE_TO_GEAR_PREFIX[ctype]
        weight = type_counts[ctype]
        note = f"Matches your roster ({prefix} weight={weight})" if weight > 0 else f"{prefix} baseline"
        for part in gear_parts:
            recs.append(TuneUpRecommendation("Type Gear", f"{prefix} {part}", note, rank))
            rank += 1

    artifact_order = (
        ("Artifact - ATK", "Artifact - CRT", "Artifact - AS", "Artifact - HP", "Artifact - DEF")
        if strategy.lower() != "survival"
        else ("Artifact - HP", "Artifact - DEF", "Artifact - ATK", "Artifact - AS", "Artifact - CRT")
    )
    for art in artifact_order:
        recs.append(TuneUpRecommendation("Artifacts", art, f"Global stat boost ({strategy})", rank))
        rank += 1

    return recs


def assess_maze_combat_risk(
    min_hp_pct: int,
    *,
    avg_hp_pct: int | None = None,
    alive_count: int | None = None,
    squad_size: int | None = None,
    relic_count: int = 0,
) -> tuple[float, str]:
    """Estimate Maze combat risk (`0.0–100.0`, label) from live squad HP, KO count, and relics."""
    eff_avg = float(avg_hp_pct) if avg_hp_pct is not None else float(min_hp_pct)
    hp_deficit = (100.0 - float(min_hp_pct)) * 0.55 + (100.0 - eff_avg) * 0.45

    ko_penalty = 0.0
    if alive_count is not None and squad_size is not None and squad_size > 0:
        ko_count = max(0, int(squad_size) - int(alive_count))
        ko_penalty = ko_count * 25.0

    relic_mitigation = min(15.0, max(0, int(relic_count)) * 2.5)
    risk = max(0.0, min(100.0, hp_deficit + ko_penalty - relic_mitigation))

    if risk >= 75.0:
        label = "CRITICAL"
    elif risk >= 55.0:
        label = "HIGH"
    elif risk >= 30.0:
        label = "MODERATE"
    else:
        label = "LOW"
    return (round(risk, 1), label)
