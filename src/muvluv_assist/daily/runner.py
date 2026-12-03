"""Sequential Daily Routine orchestrator across Activities, Simulation, Exercises, and Maze."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import time
from typing import Any

from muvluv_assist.activities.runner import (
    _HOME_TAB_PT,
    _IDLE_CLOSE_PT,
    _VOLUNTEER_CLOSE_PT,
    ExtracurricularRunner,
)
from muvluv_assist.config import AppConfig
from muvluv_assist.exercises.runner import _RESULT_HOME_PT, ExercisesRunner
from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.maze.runner import (
    MazeRunner,
    make_win32_hotkey_checker,
    resolve_hotkey_vk,
)
from muvluv_assist.maze.states import ScreenObservation, ScreenState, classify_screen
from muvluv_assist.maze.ui_graph import UiNodeMatch, resolve_ui_graph
from muvluv_assist.simulation.runner import SimulationRunner
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.vision.roi import PROMO_CLOSE_X, PROMO_OK_CENTER, SIM_BACK_PT, pil_to_bgr
from muvluv_assist.win32.input import InputController
from muvluv_assist.win32.window import GameWindowController


class DailyRoutineRunner:
    """Runs enabled daily phases in order and halts immediately on user/hotkey stop."""

    def __init__(
        self,
        cfg: AppConfig,
        window_ctrl: GameWindowController,
        input_ctrl: InputController,
        ocr: OcrEngine,
        logger: AssistLogger,
        *,
        hotkey_checker: Callable[[int], bool] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.cfg = cfg
        self.window_ctrl = window_ctrl
        self.input_ctrl = input_ctrl
        self.ocr = ocr
        self.logger = logger

        self._hotkey_checker = (
            hotkey_checker if hotkey_checker is not None else make_win32_hotkey_checker()
        )
        self._sleep = sleep_fn
        self._monotonic = monotonic_fn
        self._pause_vk = resolve_hotkey_vk(cfg.runner.pause_hotkey)
        self._stop_vk = resolve_hotkey_vk(cfg.runner.stop_hotkey)

        self.stopped: bool = False
        self.paused: bool = False
        self._stop_requested: bool = False
        self._prev_key_down: dict[int, bool] = {}
        self._active_runner: Any | None = None
        self.completed_phases: list[str] = []

    def request_stop(self) -> None:
        """Cancel the daily routine and signal any currently active sub-runner to stop."""
        self._stop_requested = True
        self.stopped = True
        active = self._active_runner
        if active is not None and hasattr(active, "stopped"):
            active.stopped = True

    def _sub_hotkey_checker(self, vk: int) -> bool:
        if self._stop_requested and vk == self._stop_vk:
            return True
        pressed = bool(self._hotkey_checker(vk))
        if pressed and vk == self._stop_vk:
            self._stop_requested = True
            self.stopped = True
        return pressed

    def _is_cancelled(self) -> bool:
        if self._stop_requested or self.stopped:
            self._stop_requested = True
            self.stopped = True
            return True
        if bool(self._hotkey_checker(self._stop_vk)):
            self._stop_requested = True
            self.stopped = True
            return True
        return False

    def _poll_hotkeys(self) -> str | None:
        stop_down = bool(self._hotkey_checker(self._stop_vk))
        if stop_down and not self._prev_key_down.get(self._stop_vk, False):
            self._prev_key_down[self._stop_vk] = True
            self._stop_requested = True
            self.stopped = True
            self.logger.status(
                f"[Daily] Stop hotkey ({self.cfg.runner.stop_hotkey}) pressed -> stopping"
            )
            return "STOP"
        self._prev_key_down[self._stop_vk] = stop_down

        pause_down = bool(self._hotkey_checker(self._pause_vk))
        if pause_down and not self._prev_key_down.get(self._pause_vk, False):
            self.paused = not self.paused
            self.logger.status(
                f"[Daily] Pause hotkey ({self.cfg.runner.pause_hotkey}) -> "
                f"{'PAUSED' if self.paused else 'RESUMED'}"
            )
        self._prev_key_down[self._pause_vk] = pause_down
        return None

    def _return_to_hub(self, *, max_steps: int = 12) -> bool:
        """Back out of sub-screens until `OUTSIDE_MAZE` is reached (or bounded steps/cancel)."""
        interval = float(getattr(self.cfg.window, "screenshot_interval_sec", 0.0) or 0.0)
        steps = 0
        while steps < max_steps:
            if self._poll_hotkeys() == "STOP" or self._is_cancelled():
                return False
            if self.paused:
                if interval > 0:
                    self._sleep(interval)
                continue

            info = self.window_ctrl.find_window()
            if info is None:
                return False
            rgb_img = self.window_ctrl.capture_rgb(info.hwnd)
            if rgb_img is None:
                return False

            client_size = (
                info.client_size
                if info.client_size[0] > 0 and info.client_size[1] > 0
                else (rgb_img.width, rgb_img.height)
            )
            bgr = pil_to_bgr(rgb_img)
            obs = classify_screen(bgr, self.ocr)

            live_state: dict[str, Any] | None = None
            ui_match: UiNodeMatch | None = None
            if hasattr(self.input_ctrl, "get_state"):
                try:
                    st = self.input_ctrl.get_state()
                    if isinstance(st, dict):
                        live_state = st
                except Exception:
                    live_state = None
            if hasattr(self.input_ctrl, "get_ui"):
                try:
                    ui_payload = self.input_ctrl.get_ui()
                    if isinstance(ui_payload, dict) and ui_payload.get("ok"):
                        ui_match = resolve_ui_graph(ui_payload, live_state)
                        if (
                            ui_match.state == ScreenState.PROMO_POPUP
                            and obs.state not in (ScreenState.PROMO_POPUP, ScreenState.TRANSITION)
                        ):
                            obs = ScreenObservation(
                                state=ScreenState.PROMO_POPUP,
                                area=obs.area,
                                progress=obs.progress,
                                ore=obs.ore,
                                header_text="UI Modal",
                            )
                        elif (
                            ui_match.state is not None
                            and obs.state in (ScreenState.UNKNOWN, ScreenState.OUTSIDE_MAZE)
                        ):
                            obs = ScreenObservation(
                                state=ui_match.state,
                                area=obs.area,
                                progress=obs.progress,
                                ore=obs.ore,
                                header_text=obs.header_text or "UI Graph",
                            )
                except Exception:
                    ui_match = None

            if obs.state == ScreenState.TRANSITION:
                steps += 1
                if interval > 0:
                    self._sleep(interval)
                continue
            if obs.state == ScreenState.OUTSIDE_MAZE:
                return True

            btns = ui_match.buttons if ui_match is not None else {}
            target_pt: tuple[int, int] | None = None
            if obs.state == ScreenState.PROMO_POPUP:
                hdr_lower = obs.header_text.lower()
                use_ok = any(
                    kw in hdr_lower
                    for kw in (
                        "announcement",
                        "level up",
                        "purchased",
                        "info",
                        "ui modal",
                        "achievements unlocked",
                        "reward",
                    )
                )
                target_pt = btns.get("popup_close") or (
                    PROMO_OK_CENTER if use_ok else PROMO_CLOSE_X
                )
            else:
                for key in (
                    "volunteer_close",
                    "idle_close",
                    "result_home",
                    "back",
                    "popup_close",
                    "home_tab",
                ):
                    if key in btns:
                        target_pt = btns[key]
                        break
            if target_pt is None:
                if obs.state == ScreenState.EXTRACURRICULAR:
                    target_pt = _VOLUNTEER_CLOSE_PT
                elif obs.state == ScreenState.IDLE_ACTIVITY:
                    target_pt = _IDLE_CLOSE_PT
                elif obs.state in (ScreenState.VICTORY, ScreenState.DEFEAT):
                    target_pt = _RESULT_HOME_PT
                elif obs.state in (
                    ScreenState.SIM_HUB,
                    ScreenState.SIM_STAGE,
                    ScreenState.EXERCISES,
                    ScreenState.QUEST_PREP,
                    ScreenState.LOBBY,
                ):
                    target_pt = SIM_BACK_PT
                else:
                    target_pt = _HOME_TAB_PT

            try:
                self.input_ctrl.click_client(info.hwnd, target_pt, client_size)
            except OSError:
                pass
            steps += 1
            if interval > 0:
                self._sleep(interval)
        return False

    def _build_activities_config(self) -> AppConfig:
        run_extra = bool(self.cfg.daily.run_extracurricular)
        run_idle = bool(self.cfg.daily.run_idle_mining)
        return replace(
            self.cfg,
            extracurricular=replace(
                self.cfg.extracurricular,
                enabled=bool(run_extra and self.cfg.extracurricular.enabled),
                collect_all=bool(run_extra and self.cfg.extracurricular.collect_all),
                do_all=bool(run_extra and self.cfg.extracurricular.do_all),
                idle_mining_collect=bool(
                    run_idle and self.cfg.extracurricular.idle_mining_collect
                ),
            ),
        )

    def _run_phase(
        self,
        phase_key: str,
        log_label: str,
        runner_cls: Any,
        *,
        max_steps_per_phase: int | None,
        use_run_loop: bool = False,
    ) -> int:
        self.logger.status(f"[Daily] {log_label}")
        runner = runner_cls(
            self.cfg,
            self.window_ctrl,
            self.input_ctrl,
            self.ocr,
            self.logger,
            hotkey_checker=self._sub_hotkey_checker,
            sleep_fn=self._sleep,
            monotonic_fn=self._monotonic,
        )
        self._active_runner = runner
        runs = (
            runner.run_loop(max_steps=max_steps_per_phase)
            if use_run_loop
            else runner.run(max_steps=max_steps_per_phase)
        )
        self._active_runner = None
        if self._is_cancelled():
            self.logger.status(f"[Daily] Cancelled during {phase_key} -> halting")
        else:
            self.completed_phases.append(phase_key)
        return runs

    def run(self, *, max_steps_per_phase: int | None = None) -> dict[str, Any]:
        """Execute enabled daily phases sequentially until complete or cancelled."""
        self.completed_phases = []
        results: dict[str, Any] = {
            "phases": self.completed_phases,
            "cancelled": False,
        }

        try:
            if not self._is_cancelled() and (
                self.cfg.daily.run_extracurricular or self.cfg.daily.run_idle_mining
            ):
                phase_cfg = self._build_activities_config()
                self.logger.status(
                    "[Daily] Phase 1: Starting Activities "
                    f"(extracurricular={self.cfg.daily.run_extracurricular}, "
                    f"idle_mining={self.cfg.daily.run_idle_mining})"
                )
                act_runner = ExtracurricularRunner(
                    phase_cfg,
                    self.window_ctrl,
                    self.input_ctrl,
                    self.ocr,
                    self.logger,
                    hotkey_checker=self._sub_hotkey_checker,
                    sleep_fn=self._sleep,
                    monotonic_fn=self._monotonic,
                )
                self._active_runner = act_runner
                act_summary = act_runner.run(max_steps=max_steps_per_phase)
                self._active_runner = None
                if self.cfg.daily.run_extracurricular:
                    results["extracurricular"] = {
                        "collected": int(act_summary.get("collected", 0)),
                        "dispatched": int(act_summary.get("dispatched", 0)),
                    }
                if self.cfg.daily.run_idle_mining:
                    results["idle_mining"] = {
                        "idle_collected": int(act_summary.get("idle_collected", 0)),
                    }
                if self._is_cancelled():
                    self.logger.status("[Daily] Cancelled during Activities -> halting")
                else:
                    if self.cfg.daily.run_extracurricular:
                        self.completed_phases.append("extracurricular")
                    if self.cfg.daily.run_idle_mining:
                        self.completed_phases.append("idle_mining")

            if not self._is_cancelled() and self.cfg.daily.run_simulation:
                if self.completed_phases:
                    self._return_to_hub()
                if not self._is_cancelled():
                    results["simulation"] = self._run_phase(
                        "simulation",
                        "Phase 2: Starting Battle Simulation",
                        SimulationRunner,
                        max_steps_per_phase=max_steps_per_phase,
                    )

            if not self._is_cancelled() and self.cfg.daily.run_exercises:
                if self.completed_phases:
                    self._return_to_hub()
                if not self._is_cancelled():
                    results["exercises"] = self._run_phase(
                        "exercises",
                        "Phase 3: Starting Exercises",
                        ExercisesRunner,
                        max_steps_per_phase=max_steps_per_phase,
                    )

            if not self._is_cancelled() and self.cfg.daily.run_maze_dive:
                if self.completed_phases:
                    self._return_to_hub()
                if not self._is_cancelled():
                    results["maze_dive"] = self._run_phase(
                        "maze_dive",
                        "Phase 4: Starting Maze Dive",
                        MazeRunner,
                        max_steps_per_phase=max_steps_per_phase,
                        use_run_loop=True,
                    )
        except KeyboardInterrupt:
            self._stop_requested = True
            self.stopped = True
            self.logger.status("[Daily] Interrupted (Ctrl+C) -> stopping cleanly")
        finally:
            self._active_runner = None
            results["cancelled"] = bool(self._stop_requested or self.stopped)
            self.logger.update_panel(
                run_num=1,
                area="daily",
                progress=f"{len(self.completed_phases)} phases",
                ore="-",
                state="STOPPED" if self.stopped else "IDLE",
                paused=False,
            )
            self.logger.status(
                f"[Daily] Finished daily routine "
                f"(phases={self.completed_phases}, cancelled={results['cancelled']})"
            )
        return results


__all__ = ["DailyRoutineRunner"]
