"""Tests for persistent area-aware TuneUpTracker and fast-exit integration."""

from __future__ import annotations

from pathlib import Path

from muvluv_assist.config import TuneUpConfig, TuneUpRule
from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.maze.tuneup import TuneUpSpender
from muvluv_assist.maze.tuneup_tracker import TuneUpTracker, parse_level_ratio
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.vision.roi import pil_to_bgr
from tests.test_runner import RecordingInput, _make_tuneup_frame


def test_parse_level_ratio():
    assert parse_level_ratio("Lv20/50") == (20, 50)
    assert parse_level_ratio("Lv 40 / 60") == (40, 60)
    assert parse_level_ratio("LvMAX") == (None, None)


def test_tracker_persistence_area_invalidation_and_daily_rollover(tmp_path: Path):
    state_path = tmp_path / "tuneup_state.json"
    tracker = TuneUpTracker.load(state_path)
    tracker.on_area_seen(49)
    tracker.record_item("Mining", None, "Mining Rate (Funds)", current_lv=20, max_lv=20, is_maxed=True)
    tracker.record_item("Artifacts", "Physical", "Artifact - ATK", current_lv=15, max_lv=20, is_maxed=False)
    tracker.mark_daily_exhausted("Skill Report I")

    reloaded = TuneUpTracker.load(state_path)
    assert reloaded.last_area == 49
    assert reloaded.is_item_done("Mining", None, "Mining Rate (Funds)") is True
    assert reloaded.is_item_done("Artifacts", "Physical", "Artifact - ATK", target_mode="level", target_level=15) is True
    assert reloaded.is_item_done("Artifacts", "Physical", "Artifact - ATK", target_mode="level", target_level=18) is False
    assert reloaded.is_item_done("Artifacts", "Physical", "Artifact - ATK", target_mode="skip") is True
    assert reloaded.is_item_done("Daily", "Skill Report I", "Aggressive Skill Report I") is True

    # Advancing to Area 50 invalidates is_maxed flags so new caps are re-checked.
    assert reloaded.on_area_seen(50) is True
    assert reloaded.is_item_done("Mining", None, "Mining Rate (Funds)") is False

    # Date rollover clears daily_exhausted.
    assert reloaded.rollover_daily_if_needed("2099-01-01") is True
    assert reloaded.is_item_done("Daily", "Skill Report I", "Aggressive Skill Report I") is False

    reloaded.reset()
    assert reloaded.last_area == 0
    assert reloaded.items == {}


def test_tuneup_spender_fast_exits_when_all_targets_done_in_tracker(tmp_path: Path):
    state_path = tmp_path / "tuneup_state.json"
    tracker = TuneUpTracker.load(state_path)
    tracker.record_item("Mining", None, "Mining Rate (Funds)", current_lv=20, max_lv=20, is_maxed=True)

    cfg = TuneUpConfig(
        use_tracker=True,
        sweep_type_gear_fallback=False,
        priority_queue=[TuneUpRule(tab="Mining", item="Mining Rate (Funds)")],
    )
    frame = pil_to_bgr(_make_tuneup_frame(500))
    inp = RecordingInput()
    logger = AssistLogger(tmp_path / "logs")
    try:
        spender = TuneUpSpender(
            cfg,
            OcrEngine(),
            inp,  # type: ignore[arg-type]
            logger,
            settle_sec=0.0,
            sleep_fn=lambda _s: None,
            tracker=tracker,
        )
        rem = spender.run_spend_session(101, (1920, 1013), lambda: frame)
        assert rem == 500
        # Fast exit only clicks Done (1755, 931), zero tab/sub-tab clicks.
        assert [xy for _, xy, _ in inp.clicks] == [(1755, 931)]
    finally:
        logger.close()
