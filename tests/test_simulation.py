"""Tests for Battle Simulation config, screen classification, and SimulationRunner FSM."""

from __future__ import annotations

from pathlib import Path
import re

import pytest
from PIL import Image, ImageDraw, ImageFont

from muvluv_assist.config import AppConfig, SimulationConfig, WindowConfig, validate_config
from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.maze.states import ScreenState, classify_screen
from muvluv_assist.simulation.runner import SimulationRunner
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.vision.roi import CANONICAL_SIZE, pil_to_bgr
from tests.test_runner import FakeWindowController, RecordingInput


@pytest.fixture(scope="module")
def ocr_engine() -> OcrEngine:
    return OcrEngine()


def _make_quest_hub_frame() -> Image.Image:
    img = Image.new("RGB", CANONICAL_SIZE, (22, 46, 98))
    draw = ImageDraw.Draw(img)
    font_lg = ImageFont.load_default(size=44)
    draw.rectangle((130, 18, 445, 84), fill=(245, 248, 252))
    draw.text((160, 28), "Quest", fill=(30, 40, 60), font=font_lg)
    draw.rectangle((400, 220, 1520, 760), fill=(245, 248, 252))
    return img


def _make_sim_hub_frame() -> Image.Image:
    img = Image.new("RGB", CANONICAL_SIZE, (22, 46, 98))
    draw = ImageDraw.Draw(img)
    font_md = ImageFont.load_default(size=32)
    draw.rectangle((130, 18, 445, 84), fill=(245, 248, 252))
    draw.text((140, 32), "Battle Simulation", fill=(30, 40, 60), font=font_md)
    draw.rectangle((100, 220, 1820, 495), fill=(240, 244, 250))
    return img


def _make_sim_stage_frame(stage: int, attempts_text: str | None = None) -> Image.Image:
    img = Image.new("RGB", CANONICAL_SIZE, (22, 46, 98))
    draw = ImageDraw.Draw(img)
    font_md = ImageFont.load_default(size=32)
    font_lg = ImageFont.load_default(size=44)
    font_sm = ImageFont.load_default(size=24)
    draw.rectangle((130, 18, 445, 84), fill=(245, 248, 252))
    draw.text((140, 32), "Battle Simulation", fill=(30, 40, 60), font=font_md)
    draw.rectangle((180, 260, 1720, 820), fill=(240, 244, 250))
    draw.rectangle((1380, 900, 1580, 990), fill=(240, 244, 250))
    draw.text((1410, 920), f"STAGE {stage}", fill=(25, 35, 55), font=font_md)
    btn_fill = (
        (120, 125, 135)
        if attempts_text and re.search(r"\b0\s*attempts?\b", attempts_text.lower())
        else (245, 70, 145)
    )
    draw.rectangle((1585, 895, 1895, 985), fill=btn_fill)
    draw.text((1680, 918), "Ready", fill=(255, 255, 255), font=font_lg)
    if attempts_text:
        draw.rectangle((1585, 855, 1895, 898), fill=(245, 248, 252))
        draw.text((1600, 862), attempts_text, fill=(25, 35, 55), font=font_sm)
    return img


def _make_quest_prep_frame(modal: str | None = None) -> Image.Image:
    img = Image.new("RGB", CANONICAL_SIZE, (22, 46, 98))
    draw = ImageDraw.Draw(img)
    font_md = ImageFont.load_default(size=32)
    draw.rectangle((130, 18, 445, 84), fill=(245, 248, 252))
    draw.text((140, 32), "Quest Preparation", fill=(30, 40, 60), font=font_md)
    draw.rectangle((400, 220, 1520, 760), fill=(245, 248, 252))
    if modal == "auto_form":
        draw.rectangle((540, 320, 1380, 390), fill=(245, 248, 252))
        draw.text((640, 338), "Select auto-formation type", fill=(25, 35, 55), font=font_md)
        draw.rectangle((695, 659, 725, 691), fill=(245, 248, 252))
        draw.line((700, 675, 710, 685, 722, 664), fill=(90, 110, 130), width=4)
    elif modal == "feature_unlocked":
        draw.rectangle((640, 180, 1280, 265), fill=(30, 140, 245))
        draw.text((760, 205), "Feature Unlocked", fill=(255, 255, 255), font=font_md)
    return img


def _make_victory_frame() -> Image.Image:
    img = Image.new("RGB", CANONICAL_SIZE, (22, 46, 98))
    draw = ImageDraw.Draw(img)
    font_lg = ImageFont.load_default(size=44)
    draw.rectangle((660, 20, 1260, 100), fill=(245, 248, 252))
    draw.text((840, 36), "VICTORY", fill=(245, 70, 145), font=font_lg)
    draw.rectangle((400, 220, 1520, 760), fill=(245, 248, 252))
    draw.rectangle((1540, 810, 1840, 960), fill=(245, 70, 145))
    draw.text((1640, 865), "Next", fill=(255, 255, 255), font=font_lg)
    return img


def _make_defeat_frame() -> Image.Image:
    img = Image.new("RGB", CANONICAL_SIZE, (22, 46, 98))
    draw = ImageDraw.Draw(img)
    font_lg = ImageFont.load_default(size=44)
    draw.rectangle((660, 20, 1260, 100), fill=(245, 248, 252))
    draw.text((860, 36), "DEFEAT", fill=(30, 40, 60), font=font_lg)
    draw.rectangle((400, 220, 1520, 760), fill=(245, 248, 252))
    draw.rectangle((1540, 810, 1840, 960), fill=(245, 70, 145))
    draw.text((1640, 865), "Next", fill=(255, 255, 255), font=font_lg)
    return img


def test_simulation_config_validation():
    cfg = AppConfig()
    validate_config(cfg)

    with pytest.raises(ValueError, match="simulation.tower"):
        validate_config(AppConfig(simulation=SimulationConfig(tower="invalid")))
    with pytest.raises(ValueError, match="simulation.auto_formation"):
        validate_config(AppConfig(simulation=SimulationConfig(auto_formation="invalid")))
    with pytest.raises(ValueError, match="max_defeat_retries"):
        validate_config(AppConfig(simulation=SimulationConfig(max_defeat_retries=-1)))


def test_classify_sim_hub_and_stage(ocr_engine: OcrEngine):
    hub_obs = classify_screen(pil_to_bgr(_make_sim_hub_frame()), ocr_engine)
    assert hub_obs.state == ScreenState.SIM_HUB

    stage_obs = classify_screen(pil_to_bgr(_make_sim_stage_frame(51)), ocr_engine)
    assert stage_obs.state == ScreenState.SIM_STAGE
    assert stage_obs.area == 51


def test_simulation_runner_flow_auto_formation_and_defeat_stop(
    tmp_path: Path, ocr_engine: OcrEngine
):
    frames = [
        _make_quest_hub_frame(),
        _make_sim_hub_frame(),
        _make_sim_stage_frame(51),
        _make_quest_prep_frame("feature_unlocked"),
        _make_quest_prep_frame(),
        _make_quest_prep_frame("auto_form"),
        _make_quest_prep_frame(),
        _make_victory_frame(),
        _make_sim_stage_frame(52),
        _make_defeat_frame(),
        _make_defeat_frame(),
    ]
    win_ctrl = FakeWindowController(frames)
    input_ctrl = RecordingInput(on_click=lambda _xy: win_ctrl.advance())
    cfg = AppConfig(
        window=WindowConfig(screenshot_interval_sec=0.0),
        simulation=SimulationConfig(
            tower="all_attributes",
            auto_run=True,
            max_defeat_retries=1,
            auto_formation="attack",
        ),
    )

    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = SimulationRunner(
            cfg,
            win_ctrl,
            input_ctrl,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _sec: None,
        )
        assert runner.step_once() == "Nav -> SIMULATE BATTLE"
        assert runner.step_once() == "Sim Hub -> all_attributes"
        assert runner.step_once() == "Sim Stage -> Ready"
        assert runner.step_once() == "Quest Prep -> close Feature Unlocked"
        assert runner.step_once() == "Quest Prep -> Auto"
        assert runner.step_once() == "Auto-formation -> attack"
        assert runner.step_once() == "Quest Prep -> Deploy"
        assert runner.step_once() == "Victory -> Next"
        assert runner.completed_runs == 1
        assert runner.step_once() == "Sim Stage -> Ready"
        assert runner.current_stage == 52
        assert runner.step_once() == "Defeat -> retry"
        assert runner.step_once() == "STOP"
        assert runner.stopped is True
    finally:
        logger.close()


def test_simulation_runner_daily_then_all_switches_on_zero_attempts(
    tmp_path: Path, ocr_engine: OcrEngine
):
    frames = [
        _make_sim_hub_frame(),
        _make_sim_stage_frame(1, "0 attempts left today"),
        _make_sim_hub_frame(),
    ]
    win_ctrl = FakeWindowController(frames)
    input_ctrl = RecordingInput(on_click=lambda _xy: win_ctrl.advance())
    cfg = AppConfig(
        window=WindowConfig(screenshot_interval_sec=0.0),
        simulation=SimulationConfig(tower="daily_then_all", stop_on_zero_attempts=True),
    )
    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = SimulationRunner(
            cfg,
            win_ctrl,
            input_ctrl,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _sec: None,
        )
        assert runner.step_once() == "Sim Hub -> aggressive"
        assert runner.step_once() == "0 attempts -> smart"
        assert runner.active_tower == "smart"
        assert runner.step_once() == "Sim Hub -> smart"
    finally:
        logger.close()


def test_level_up_overlay_classified_as_promo_and_dismissed(
    tmp_path: Path, ocr_engine: OcrEngine
):
    img = Image.new("RGB", CANONICAL_SIZE, (15, 22, 38))
    draw = ImageDraw.Draw(img)
    font_lg = ImageFont.load_default(size=44)
    draw.rectangle((620, 180, 1300, 265), fill=(245, 248, 252))
    draw.text((820, 200), "LEVEL UP", fill=(245, 70, 145), font=font_lg)
    draw.rectangle((620, 320, 1300, 620), fill=(240, 244, 250))

    obs = classify_screen(pil_to_bgr(img), ocr_engine)
    assert obs.state == ScreenState.PROMO_POPUP
    assert obs.header_text == "LEVEL UP"

    win_ctrl = FakeWindowController([img])
    input_ctrl = RecordingInput(on_click=lambda _xy: win_ctrl.advance())
    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = SimulationRunner(
            AppConfig(window=WindowConfig(screenshot_interval_sec=0.0)),
            win_ctrl,
            input_ctrl,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _sec: None,
        )
        assert runner.step_once() == "Promo -> dismiss"
        assert [xy for _, xy, _ in input_ctrl.clicks] == [(960, 900)]
    finally:
        logger.close()


def test_sim_defeat_top_banner_and_retry_classified_as_defeat(ocr_engine: OcrEngine):
    img = Image.new("RGB", CANONICAL_SIZE, (15, 22, 38))
    draw = ImageDraw.Draw(img)
    font_lg = ImageFont.load_default(size=44)
    draw.rectangle((400, 30, 1520, 220), fill=(245, 248, 252))
    draw.text((840, 95), "DEFERT", fill=(40, 50, 65), font=font_lg)
    draw.rectangle((380, 880, 720, 975), fill=(245, 248, 252))
    draw.text((400, 905), "Battle Report", fill=(30, 40, 60), font=font_lg)
    draw.rectangle((1530, 880, 1890, 980), fill=(245, 248, 252))
    draw.text((1650, 905), "Retry", fill=(30, 40, 60), font=font_lg)

    obs = classify_screen(pil_to_bgr(img), ocr_engine)
    assert obs.state == ScreenState.DEFEAT


def test_sim_combat_skip_uses_combat_skip_box_center(
    tmp_path: Path, ocr_engine: OcrEngine
):
    img = Image.new("RGB", CANONICAL_SIZE, (16, 36, 92))
    draw = ImageDraw.Draw(img)
    font_md = ImageFont.load_default(size=32)
    draw.rectangle((400, 220, 1520, 760), fill=(245, 248, 252))
    draw.rectangle((1715, 65, 1890, 128), fill=(0, 210, 245))
    draw.text((1765, 80), "SKIP", fill=(255, 255, 255), font=font_md)

    win_ctrl = FakeWindowController([img])
    input_ctrl = RecordingInput(on_click=lambda _xy: win_ctrl.advance())
    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = SimulationRunner(
            AppConfig(
                window=WindowConfig(screenshot_interval_sec=0.0),
                simulation=SimulationConfig(auto_skip=True),
            ),
            win_ctrl,
            input_ctrl,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _sec: None,
        )
        assert runner.step_once() == "Combat -> SKIP"
        assert [xy for _, xy, _ in input_ctrl.clicks] == [(1802, 96)]
    finally:
        logger.close()


def test_empty_team_auto_balances_and_toggles_equip_memory(
    tmp_path: Path, ocr_engine: OcrEngine
):
    empty_prep = _make_quest_prep_frame()  # dark-maroon disabled Deploy button -> empty team
    ImageDraw.Draw(empty_prep).rectangle((1585, 895, 1895, 985), fill=(95, 30, 48))
    auto_modal_checked = _make_quest_prep_frame("auto_form")

    auto_modal_unchecked = _make_quest_prep_frame()
    d = ImageDraw.Draw(auto_modal_unchecked)
    font_md = ImageFont.load_default(size=32)
    d.rectangle((540, 320, 1380, 390), fill=(245, 248, 252))
    d.text((640, 338), "Select auto-formation type", fill=(25, 35, 55), font=font_md)
    d.rectangle((695, 659, 725, 691), fill=(245, 248, 252))

    ready_prep = _make_quest_prep_frame()
    ImageDraw.Draw(ready_prep).rectangle((1585, 895, 1895, 985), fill=(245, 70, 145))

    win_ctrl = FakeWindowController(
        [empty_prep, auto_modal_checked, auto_modal_unchecked, ready_prep]
    )
    input_ctrl = RecordingInput(on_click=lambda _xy: win_ctrl.advance())
    cfg = AppConfig(
        window=WindowConfig(screenshot_interval_sec=0.0),
        simulation=SimulationConfig(auto_formation="none", equip_memory=False),
    )
    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = SimulationRunner(
            cfg,
            win_ctrl,
            input_ctrl,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _sec: None,
        )
        assert runner.step_once() == "Quest Prep -> Auto"
        assert runner.step_once() == "Auto-formation -> toggle Equip Memory"
        assert runner.step_once() == "Auto-formation -> balance"
        assert runner.step_once() == "Quest Prep -> Deploy"
        assert [xy for _, xy, _ in input_ctrl.clicks] == [
            (1740, 835),
            (710, 675),
            (1170, 505),
            (1740, 940),
        ]
    finally:
        logger.close()


def test_ten_attempts_left_not_treated_as_zero_attempts(
    tmp_path: Path, ocr_engine: OcrEngine
):
    frame = _make_sim_stage_frame(11, "10 attempts left today")
    win_ctrl = FakeWindowController([frame])
    input_ctrl = RecordingInput(on_click=lambda _xy: win_ctrl.advance())
    cfg = AppConfig(
        window=WindowConfig(screenshot_interval_sec=0.0),
        simulation=SimulationConfig(tower="daily_then_all", stop_on_zero_attempts=True),
    )
    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = SimulationRunner(
            cfg,
            win_ctrl,
            input_ctrl,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _sec: None,
        )
        assert runner.step_once() == "Sim Stage -> Ready"
        assert runner.active_tower == "aggressive"
        assert [xy for _, xy, _ in input_ctrl.clicks] == [(1740, 940)]
    finally:
        logger.close()


def test_disabled_maroon_ready_button_switches_tower_without_attempts_ocr(
    tmp_path: Path, ocr_engine: OcrEngine
):
    frame = _make_sim_stage_frame(11)
    draw = ImageDraw.Draw(frame)
    draw.rectangle((1585, 895, 1895, 985), fill=(95, 30, 48))
    draw.text((1680, 918), "Ready", fill=(180, 160, 165), font=ImageFont.load_default(size=44))

    win_ctrl = FakeWindowController([frame])
    input_ctrl = RecordingInput(on_click=lambda _xy: win_ctrl.advance())
    cfg = AppConfig(
        window=WindowConfig(screenshot_interval_sec=0.0),
        simulation=SimulationConfig(tower="daily_then_all", stop_on_zero_attempts=True),
    )
    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = SimulationRunner(
            cfg,
            win_ctrl,
            input_ctrl,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _sec: None,
        )
        assert runner.step_once() == "0 attempts -> smart"
        assert runner.active_tower == "smart"
        assert [xy for _, xy, _ in input_ctrl.clicks] == [(70, 50)]
    finally:
        logger.close()


def test_simulation_direct_bridge_skip_fallback_and_pacing(tmp_path: Path, ocr_engine: OcrEngine, monkeypatch):
    import numpy as np
    from muvluv_assist.vision.roi import COMBAT_SKIP_BOX

    monkeypatch.setattr("muvluv_assist.simulation.runner.has_skip_button", lambda _b: True)
    combat_bgr = np.zeros((1013, 1920, 3), dtype=np.uint8)

    class BridgeSimInput(RecordingInput):
        def __init__(self, skip_res):
            super().__init__()
            self.skip_res = skip_res
            self.skip_calls = 0

        def trigger_battle_skip(self):
            self.skip_calls += 1
            return self.skip_res

    sleeps: list[float] = []
    inp_ok = BridgeSimInput({"ok": True, "skipped": True})
    logger = AssistLogger(tmp_path / "sim_bridge")
    try:
        runner = SimulationRunner(
            AppConfig(
                window=WindowConfig(bypass_skip_lock=True, min_battle_interval_sec=4.0),
                simulation=SimulationConfig(auto_skip=True),
            ),
            FakeWindowController([]),
            inp_ok,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=sleeps.append,
            monotonic_fn=lambda: 12.5,
        )
        assert runner._handle_combat(combat_bgr, 1, (1920, 1013), 12.5) == "Combat -> SKIP"
        assert inp_ok.skip_calls == 1
        assert inp_ok.clicks == []

        runner._last_battle_at = 10.0
        runner._enforce_battle_pacing()
        assert sleeps == [1.5]
    finally:
        logger.close()

    inp_fb = BridgeSimInput({"ok": True, "skipped": False})
    logger2 = AssistLogger(tmp_path / "sim_fb")
    try:
        runner2 = SimulationRunner(
            AppConfig(
                window=WindowConfig(bypass_skip_lock=True),
                simulation=SimulationConfig(auto_skip=True),
            ),
            FakeWindowController([]),
            inp_fb,
            ocr_engine,
            logger2,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _s: None,
        )
        assert runner2._handle_combat(combat_bgr, 1, (1920, 1013), 20.0) == "Combat -> SKIP"
        assert inp_fb.skip_calls == 1
        assert len(inp_fb.clicks) == 1
        assert inp_fb.clicks[0][1] == COMBAT_SKIP_BOX.center
    finally:
        logger2.close()


def test_simulation_hybrid_live_attempts_and_ocr_fallback(tmp_path: Path, ocr_engine: OcrEngine, monkeypatch):
    import numpy as np
    from muvluv_assist.maze.states import ScreenObservation, ScreenState
    from muvluv_assist.vision.roi import SIM_BACK_PT, SIM_READY_CTA_PT

    class LiveSimInput(RecordingInput):
        def __init__(self, state_payload):
            super().__init__()
            self.state_payload = state_payload

        def get_state(self):
            return self.state_payload

    blank_bgr = np.zeros((1013, 1920, 3), dtype=np.uint8)
    cfg = AppConfig(
        simulation=SimulationConfig(tower="daily_then_all", stop_on_zero_attempts=True),
    )
    cfg.simulation.tower = "daily_then_all"
    inp = LiveSimInput({"ok": True, "simulation": {"attempts_left": {"aggressive": 0}}})
    logger = AssistLogger(tmp_path / "sim_live")
    try:
        runner = SimulationRunner(
            cfg,
            FakeWindowController([]),
            inp,
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _s: None,
        )
        runner._tick_live_state = inp.state_payload
        res = runner._handle_sim_stage(ScreenObservation(state=ScreenState.SIM_STAGE, area=1), blank_bgr, 1, (1920, 1013))
        assert res == "0 attempts -> smart"
        assert inp.clicks[0][1] == SIM_BACK_PT

        # Fallback to OCR + pink CTA when live attempts_left is absent
        monkeypatch.setattr("muvluv_assist.simulation.runner.classify_button_color", lambda _b, _box: "pink")
        runner._tick_live_state = None
        res2 = runner._handle_sim_stage(ScreenObservation(state=ScreenState.SIM_STAGE, area=1), blank_bgr, 1, (1920, 1013))
        assert res2 == "Sim Stage -> Ready"
        assert inp.clicks[-1][1] == SIM_READY_CTA_PT
    finally:
        logger.close()
