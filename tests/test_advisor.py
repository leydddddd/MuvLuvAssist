"""Unit tests for Milestone 2 — Smart Maze Relic & Tune-Up Advisor + Fast Direct Bridge Skip."""

from __future__ import annotations

import numpy as np

from muvluv_assist.config import AppConfig
from muvluv_assist.data.master_db import MasterDB
from muvluv_assist.maze.advisor import (
    recommend_relic_priority,
    recommend_tuneup_priority,
    score_relic_text,
)
from muvluv_assist.maze.policies import choose_relic_card
from muvluv_assist.maze.runner import MazeRunner
from muvluv_assist.solver.roster import RosterEntry
from muvluv_assist.vision.roi import RELIC_CARD_BOXES


class _FakeOcr:
    def __init__(self, texts: list[str]) -> None:
        self._texts = list(texts)
        self._idx = 0

    def read_text(self, _crop: np.ndarray) -> str:
        if self._idx >= len(self._texts):
            return ""
        val = self._texts[self._idx]
        self._idx += 1
        return val


def test_score_relic_text_respects_strategy():
    off_score, off_tags = score_relic_text("Berserk Core", "All allies +25% ATK and +15% Crit", strategy="offense")
    def_score, _ = score_relic_text("Aegis Plate", "All allies gain 20% Shield and +15% DEF", strategy="offense")
    assert off_score > def_score
    assert "atk" in off_tags and "crit" in off_tags

    surv_off, _ = score_relic_text("Berserk Core", "All allies +25% ATK", strategy="survival")
    surv_def, _ = score_relic_text("Aegis Plate", "All allies gain 20% Shield and recover 15% HP", strategy="survival")
    assert surv_def > surv_off


def test_recommend_relic_priority_ranks_master_db_rows():
    db = MasterDB(
        tables={
            "MazeRelicMaster": [
                {
                    "Id": 1,
                    "Names": {"2": "Rusty Bolt"},
                    "Descriptions": {"2": "Minor trinket."},
                    "Rarity": 1,
                    "MaxRarity": 1,
                },
                {
                    "Id": 2,
                    "Names": {"2": "Overdrive Core"},
                    "Descriptions": {"3": "All allies gain <color=#27D327>30% ATK</color> and <color=#27D327>20% Speed</color>."},
                    "Rarity": 3,
                    "MaxRarity": 3,
                },
            ]
        },
        enums={},
    )
    recs = recommend_relic_priority(db, strategy="balanced", limit=10)
    assert len(recs) == 2
    assert recs[0].name == "Overdrive Core"
    assert recs[0].score > recs[1].score


def test_recommend_tuneup_priority_weights_owned_roster_type():
    db = MasterDB(
        tables={
            "CharacterMaster": [
                {"Id": 101, "Type": 2},  # EN
                {"Id": 102, "Type": 2},  # EN
                {"Id": 103, "Type": 1},  # Physical
            ]
        },
        enums={},
    )
    roster = {
        101: RosterEntry(101, owned=True, level=95, rarity=7),
        102: RosterEntry(102, owned=True, level=90, rarity=6),
        103: RosterEntry(103, owned=True, level=10, rarity=4),
    }
    recs = recommend_tuneup_priority(db, roster, strategy="balanced")
    assert recs[0].tab == "Daily"
    assert recs[1].tab == "Mining"
    first_gear = next(r for r in recs if r.tab == "Type Gear")
    assert first_gear.target.startswith("EN Type ")


def test_choose_relic_card_uses_smart_advisor_when_no_manual_match():
    bgr = np.zeros((1013, 1920, 3), dtype=np.uint8)
    # 3 cards x (title, body) = 6 OCR reads; card 2 is clearly strongest
    ocr = _FakeOcr(
        [
            "Plain Stone",
            "No effect",
            "Overdrive Blade",
            "All allies +30% ATK and +20% Crit",
            "Old Coin",
            "Flavor text",
        ]
    )
    pt, summary = choose_relic_card(
        bgr, ocr, relic_priority=["NonExistentRelic"], use_smart_fallback=True
    )
    assert pt == RELIC_CARD_BOXES[1].center
    assert "advisor score=" in summary
    assert "Overdrive Blade" in summary


def test_maze_runner_direct_bridge_skips_without_waiting_for_visual_skip_button(tmp_path):
    class _DummyBridgeInput:
        def __init__(self) -> None:
            self.skip_calls = 0

        def trigger_battle_skip(self):
            self.skip_calls += 1
            return {"ok": True, "skipped": True}

    class _DummyLogger:
        def status(self, _msg: str) -> None:
            pass

        def debug(self, _msg: str) -> None:
            pass

    cfg = AppConfig()
    cfg.combat.auto_skip = True
    cfg.combat.skip_retry_sec = 1.5
    cfg.window.bypass_skip_lock = True

    bridge = _DummyBridgeInput()
    runner = MazeRunner(cfg=cfg, window_ctrl=None, input_ctrl=bridge, ocr=None, logger=_DummyLogger())
    # Pure black frame -> has_skip_button(bgr) is False, yet Direct Bridge skips immediately
    black_bgr = np.zeros((1013, 1920, 3), dtype=np.uint8)
    res = runner._handle_combat(black_bgr, hwnd=1, client_size=(1920, 1013), now=10.0)
    assert res == "Combat -> SKIP"
    assert bridge.skip_calls == 1
