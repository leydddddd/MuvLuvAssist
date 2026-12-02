"""Offline owned-roster management, stage threat analysis, and counter-team solver."""

from muvluv_assist.solver.analyzer import StageThreatReport, analyze_enemy_party, analyze_simulation_stage
from muvluv_assist.solver.matcher import TeamRecommendation, recommend_teams
from muvluv_assist.solver.roster import (
    RosterEntry,
    UnitStats,
    character_display_name,
    compute_unit_stats,
    load_roster,
    save_roster,
)

__all__ = [
    "RosterEntry",
    "StageThreatReport",
    "TeamRecommendation",
    "UnitStats",
    "analyze_enemy_party",
    "analyze_simulation_stage",
    "character_display_name",
    "compute_unit_stats",
    "load_roster",
    "recommend_teams",
    "save_roster",
]
