"""Tests for DailyRoutineRunner orchestration, phase ordering, and cancellation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
import pytest

from muvluv_assist.config import (
    AppConfig,
    DailyRoutineConfig,
    ExtracurricularConfig,
    WindowConfig,
)
from muvluv_assist.daily.runner import DailyRoutineRunner
from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.vision.roi import CANONICAL_SIZE
from tests.test_runner import FakeWindowController, RecordingInput


@pytest.fixture(scope="module")
def ocr_engine() -> OcrEngine:
    return OcrEngine()


def _make_outside_frame(badge_text: str) -> Image.Image:
    img = Image.new("RGB", CANONICAL_SIZE, (22, 46, 98))
    draw = ImageDraw.Draw(img)
    font_lg = ImageFont.load_default(size=44)
    draw.rectangle((130, 18, 445, 84), fill=(245, 248, 252))
    draw.text((150, 28), badge_text, fill=(30, 40, 60), font=font_lg)
    draw.rectangle((400, 220, 1520, 760), fill=(240, 244, 250))
    return img


def test_daily_routine_executes_all_enabled_phases_in_order(
    tmp_path: Path, ocr_engine: OcrEngine, monkeypatch
):
    call_order: list[tuple[str, Any]] = []

    class FakeExtracurricularRunner:
        def __init__(self, cfg, window_ctrl, input_ctrl, ocr, logger, *, hotkey_checker=None, sleep_fn=None, monotonic_fn=None):
            self.cfg = cfg
            self.stopped = False
            call_order.append(("extracurricular_init", (
                cfg.extracurricular.enabled,
                cfg.extracurricular.collect_all,
                cfg.extracurricular.do_all,
                cfg.extracurricular.idle_mining_collect,
            )))

        def run(self, *, max_steps=None):
            call_order.append(("extracurricular_run", max_steps))
            # Sub-runners set stopped=True upon clean completion; must NOT cancel daily routine.
            self.stopped = True
            return {"collected": 1, "dispatched": 1, "idle_collected": 1}

    class FakeSimulationRunner:
        def __init__(self, cfg, window_ctrl, input_ctrl, ocr, logger, *, hotkey_checker=None, sleep_fn=None, monotonic_fn=None):
            self.stopped = False
            call_order.append(("simulation_init", cfg.simulation.tower))

        def run(self, *, max_steps=None):
            call_order.append(("simulation_run", max_steps))
            self.stopped = True
            return 2

    class FakeExercisesRunner:
        def __init__(self, cfg, window_ctrl, input_ctrl, ocr, logger, *, hotkey_checker=None, sleep_fn=None, monotonic_fn=None):
            self.stopped = False
            call_order.append(("exercises_init", cfg.exercises.difficulty))

        def run(self, *, max_steps=None):
            call_order.append(("exercises_run", max_steps))
            self.stopped = True
            return 1

    class FakeMazeRunner:
        def __init__(self, cfg, window_ctrl, input_ctrl, ocr, logger, *, hotkey_checker=None, sleep_fn=None, monotonic_fn=None):
            self.stopped = False
            call_order.append(("maze_init", cfg.start_area.mode))

        def run_loop(self, max_steps=None):
            call_order.append(("maze_run", max_steps))
            return 1

    monkeypatch.setattr("muvluv_assist.daily.runner.ExtracurricularRunner", FakeExtracurricularRunner)
    monkeypatch.setattr("muvluv_assist.daily.runner.SimulationRunner", FakeSimulationRunner)
    monkeypatch.setattr("muvluv_assist.daily.runner.ExercisesRunner", FakeExercisesRunner)
    monkeypatch.setattr("muvluv_assist.daily.runner.MazeRunner", FakeMazeRunner)

    cfg = AppConfig(
        window=WindowConfig(screenshot_interval_sec=0.0),
        daily=DailyRoutineConfig(
            run_extracurricular=True,
            run_idle_mining=True,
            run_simulation=True,
            run_exercises=True,
            run_maze_dive=True,
        ),
    )
    logger = AssistLogger(tmp_path / "logs")
    try:
        runner = DailyRoutineRunner(
            cfg,
            FakeWindowController([]),
            RecordingInput(),
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _s: None,
        )
        summary = runner.run(max_steps_per_phase=5)
        assert runner.stopped is False
        assert summary["cancelled"] is False
        assert summary["phases"] == [
            "extracurricular",
            "idle_mining",
            "simulation",
            "exercises",
            "maze_dive",
        ]
        assert summary["extracurricular"] == {"collected": 1, "dispatched": 1}
        assert summary["idle_mining"] == {"idle_collected": 1}
        assert summary["simulation"] == 2
        assert summary["exercises"] == 1
        assert summary["maze_dive"] == 1
        assert call_order == [
            ("extracurricular_init", (True, True, True, True)),
            ("extracurricular_run", 5),
            ("simulation_init", "all_attributes"),
            ("simulation_run", 5),
            ("exercises_init", "highest"),
            ("exercises_run", 5),
            ("maze_init", "current"),
            ("maze_run", 5),
        ]
    finally:
        logger.close()


def test_daily_routine_halts_immediately_on_f9_stop_hotkey_and_request_stop(
    tmp_path: Path, ocr_engine: OcrEngine, monkeypatch
):
    launched: list[str] = []
    f9_active = [False]

    class StopHotkeyExtracurricular:
        def __init__(self, cfg, window_ctrl, input_ctrl, ocr, logger, *, hotkey_checker=None, sleep_fn=None, monotonic_fn=None):
            self._hotkey_checker = hotkey_checker
            self.stopped = False
            launched.append("extracurricular")

        def run(self, *, max_steps=None):
            f9_active[0] = True
            if self._hotkey_checker(0x78):  # F9 stop hotkey triggered mid-phase
                self.stopped = True
            return {"collected": 0, "dispatched": 0, "idle_collected": 0}

    class ShouldNotRun:
        def __init__(self, *args, **kwargs):
            launched.append("should_not_run")
            raise AssertionError("Later phase must not launch after stop")

    monkeypatch.setattr("muvluv_assist.daily.runner.ExtracurricularRunner", StopHotkeyExtracurricular)
    monkeypatch.setattr("muvluv_assist.daily.runner.SimulationRunner", ShouldNotRun)
    monkeypatch.setattr("muvluv_assist.daily.runner.ExercisesRunner", ShouldNotRun)
    monkeypatch.setattr("muvluv_assist.daily.runner.MazeRunner", ShouldNotRun)

    cfg = AppConfig(
        daily=DailyRoutineConfig(
            run_extracurricular=True,
            run_idle_mining=True,
            run_simulation=True,
            run_exercises=True,
            run_maze_dive=True,
        )
    )
    logger = AssistLogger(tmp_path / "logs_f9")
    try:
        runner = DailyRoutineRunner(
            cfg,
            FakeWindowController([]),
            RecordingInput(),
            ocr_engine,
            logger,
            hotkey_checker=lambda vk: f9_active[0] and vk == 0x78,
            sleep_fn=lambda _s: None,
        )
        summary = runner.run()
        assert runner.stopped is True
        assert summary["cancelled"] is True
        assert launched == ["extracurricular"]
    finally:
        logger.close()

    # Also verify UI-style request_stop() mid-phase halts later phases immediately
    launched.clear()
    runner_ref: list[DailyRoutineRunner] = []

    class RequestStopExtracurricular:
        def __init__(self, cfg, window_ctrl, input_ctrl, ocr, logger, *, hotkey_checker=None, sleep_fn=None, monotonic_fn=None):
            self.stopped = False
            launched.append("extracurricular")

        def run(self, *, max_steps=None):
            runner_ref[0].request_stop()
            return {"collected": 0, "dispatched": 0, "idle_collected": 0}

    monkeypatch.setattr("muvluv_assist.daily.runner.ExtracurricularRunner", RequestStopExtracurricular)
    logger2 = AssistLogger(tmp_path / "logs_req")
    try:
        r2 = DailyRoutineRunner(
            cfg,
            FakeWindowController([]),
            RecordingInput(),
            ocr_engine,
            logger2,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _s: None,
        )
        runner_ref.append(r2)
        summary2 = r2.run()
        assert r2.stopped is True
        assert summary2["cancelled"] is True
        assert launched == ["extracurricular"]
    finally:
        logger2.close()


def test_daily_routine_skips_unchecked_phases_and_adjusts_extracurricular_copy(
    tmp_path: Path, ocr_engine: OcrEngine, monkeypatch
):
    seen_phases: list[str] = []
    seen_extra_cfg: list[ExtracurricularConfig] = []

    class FakeExtra:
        def __init__(self, cfg, *args, **kwargs):
            seen_phases.append("activities")
            seen_extra_cfg.append(cfg.extracurricular)
            self.stopped = False

        def run(self, *, max_steps=None):
            self.stopped = True
            return {"collected": 0, "dispatched": 0, "idle_collected": 1}

    class FakeSim:
        def __init__(self, *args, **kwargs):
            seen_phases.append("simulation")
            self.stopped = False

        def run(self, *, max_steps=None):
            self.stopped = True
            return 0

    class FakeEx:
        def __init__(self, *args, **kwargs):
            seen_phases.append("exercises")
            self.stopped = False

        def run(self, *, max_steps=None):
            self.stopped = True
            return 1

    class FakeMaze:
        def __init__(self, *args, **kwargs):
            seen_phases.append("maze")
            self.stopped = False

        def run_loop(self, max_steps=None):
            return 1

    monkeypatch.setattr("muvluv_assist.daily.runner.ExtracurricularRunner", FakeExtra)
    monkeypatch.setattr("muvluv_assist.daily.runner.SimulationRunner", FakeSim)
    monkeypatch.setattr("muvluv_assist.daily.runner.ExercisesRunner", FakeEx)
    monkeypatch.setattr("muvluv_assist.daily.runner.MazeRunner", FakeMaze)

    cfg = AppConfig(
        extracurricular=ExtracurricularConfig(
            enabled=True, collect_all=True, do_all=True, idle_mining_collect=True
        ),
        daily=DailyRoutineConfig(
            run_extracurricular=False,
            run_idle_mining=True,
            run_simulation=False,
            run_exercises=True,
            run_maze_dive=False,
        ),
    )
    logger = AssistLogger(tmp_path / "logs_skip")
    try:
        runner = DailyRoutineRunner(
            cfg,
            FakeWindowController([]),
            RecordingInput(),
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _s: None,
        )
        summary = runner.run()
        assert seen_phases == ["activities", "exercises"]
        assert summary["phases"] == ["idle_mining", "exercises"]
        assert seen_extra_cfg[0].enabled is False
        assert seen_extra_cfg[0].collect_all is False
        assert seen_extra_cfg[0].do_all is False
        assert seen_extra_cfg[0].idle_mining_collect is True
        # Original config must remain untouched
        assert cfg.extracurricular.enabled is True
        assert cfg.extracurricular.collect_all is True
        assert cfg.extracurricular.do_all is True
    finally:
        logger.close()

    # Subcase: both extracurricular and idle mining unchecked -> ExtracurricularRunner not invoked
    seen_phases.clear()
    cfg2 = AppConfig(
        daily=DailyRoutineConfig(
            run_extracurricular=False,
            run_idle_mining=False,
            run_simulation=True,
            run_exercises=False,
            run_maze_dive=False,
        )
    )
    logger2 = AssistLogger(tmp_path / "logs_sim_only")
    try:
        runner2 = DailyRoutineRunner(
            cfg2,
            FakeWindowController([]),
            RecordingInput(),
            ocr_engine,
            logger2,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _s: None,
        )
        summary2 = runner2.run()
        assert seen_phases == ["simulation"]
        assert summary2["phases"] == ["simulation"]
    finally:
        logger2.close()


def test_daily_routine_real_subrunners_clean_exhaustion_continues_next_phase(
    tmp_path: Path, ocr_engine: OcrEngine
):
    """Real ExtracurricularRunner + SimulationRunner + ExercisesRunner proceed when each finishes cleanly."""

    class BridgeInput(RecordingInput):
        def get_state(self) -> dict[str, Any]:
            return {
                "ok": True,
                "in_battle": False,
                "extracurricular": {"done_count": 0, "doing_count": 3, "unset_count": 0},
                "simulation": {
                    "towers": {
                        "all_attributes": {"current_stage": 1, "attempts_left": 0, "is_open_today": True}
                    }
                },
                "exercises": {"attempts_left": 0, "daily_try_limit": 2},
            }

        def get_ui(self) -> dict[str, Any]:
            return {"ok": True, "active_screen": "Home", "buttons": []}

    frames = [_make_outside_frame("Home")] * 10
    cfg = AppConfig(
        window=WindowConfig(screenshot_interval_sec=0.0),
        extracurricular=ExtracurricularConfig(idle_mining_collect=False),
        daily=DailyRoutineConfig(
            run_extracurricular=True,
            run_idle_mining=False,
            run_simulation=True,
            run_exercises=True,
            run_maze_dive=False,
        ),
    )
    logger = AssistLogger(tmp_path / "logs_real")
    try:
        runner = DailyRoutineRunner(
            cfg,
            FakeWindowController(frames),
            BridgeInput(),
            ocr_engine,
            logger,
            hotkey_checker=lambda _vk: False,
            sleep_fn=lambda _s: None,
        )
        summary = runner.run(max_steps_per_phase=5)
        assert summary["cancelled"] is False
        assert summary["phases"] == ["extracurricular", "simulation", "exercises"]
        assert summary["simulation"] == 0
        assert summary["exercises"] == 0
    finally:
        logger.close()
