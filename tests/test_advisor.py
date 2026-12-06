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

        def update_panel(self, **_kw) -> None:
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


def test_maze_runner_uses_memorydb_min_hp_without_ocr(monkeypatch):
    from muvluv_assist.maze.policies import RouteNode
    from muvluv_assist.vision.roi import Box

    nodes = [
        RouteNode("RISKY_BATTLE", (500, 220), Box(400, 120, 600, 320), False),
        RouteNode("REST", (500, 440), Box(400, 340, 600, 540), False),
    ]
    monkeypatch.setattr("muvluv_assist.maze.runner.detect_route_nodes", lambda _b, _o: nodes)

    def _boom(_b, _o):
        raise AssertionError("OCR read_lowest_squad_hp should not be called when MemoryDB provides min_hp_pct")

    monkeypatch.setattr("muvluv_assist.maze.runner.read_lowest_squad_hp", _boom)

    clicks: list[tuple[int, int]] = []

    class _FakeInput:
        def click_client(self, _hwnd, pt, _client_size):
            clicks.append(pt)
            return True

    class _DummyLogger:
        def status(self, _msg: str) -> None:
            pass

        def debug(self, _msg: str) -> None:
            pass

        def update_panel(self, **_kw) -> None:
            pass

    cfg = AppConfig()
    cfg.route.rest_hp_threshold = 60
    runner = MazeRunner(cfg=cfg, window_ctrl=None, input_ctrl=_FakeInput(), ocr=None, logger=_DummyLogger())
    runner._tick_live_state = {"maze": {"min_hp_pct": 35, "avg_hp_pct": 50, "alive_count": 4}}

    res = runner._handle_select_route(np.zeros((1013, 1920, 3), dtype=np.uint8), 1, (1920, 1013))
    assert res == "Route select REST"
    assert runner._last_min_hp_pct == 35
    assert clicks == [(500, 440)]


def test_smart_risk_routing_avoids_risky_and_critical_battles():
    from muvluv_assist.config import RouteConfig
    from muvluv_assist.maze.advisor import assess_maze_combat_risk
    from muvluv_assist.maze.policies import RouteNode, choose_route_node
    from muvluv_assist.vision.roi import Box

    low_risk, low_lbl = assess_maze_combat_risk(95, avg_hp_pct=98, alive_count=6, squad_size=6, relic_count=4)
    assert low_lbl == "LOW" and low_risk < 30.0

    crit_risk, crit_lbl = assess_maze_combat_risk(25, avg_hp_pct=40, alive_count=4, squad_size=6, relic_count=0)
    assert crit_lbl == "CRITICAL" and crit_risk >= 75.0

    nodes = [
        RouteNode("RISKY_BATTLE", (500, 220), Box(400, 120, 600, 320), False),
        RouteNode("BATTLE", (500, 440), Box(400, 340, 600, 540), False),
        RouteNode("EVENT", (500, 660), Box(400, 560, 600, 760), False),
    ]
    cfg = RouteConfig(
        priority=["RISKY_BATTLE", "BATTLE", "EVENT"],
        rest_hp_threshold=50,
        smart_risk_routing=True,
        risky_battle_min_hp=70,
    )

    # Healthy squad takes RISKY_BATTLE as configured
    chosen_ok = choose_route_node(nodes, 95, cfg, avg_hp_pct=98, alive_count=6, squad_size=6, relic_count=3)
    assert chosen_ok is not None and chosen_ok.node_type == "RISKY_BATTLE"

    # Injured squad (62% HP < 70%) demotes RISKY_BATTLE -> picks BATTLE
    chosen_mid = choose_route_node(nodes, 62, cfg, avg_hp_pct=68, alive_count=6, squad_size=6, relic_count=0)
    assert chosen_mid is not None and chosen_mid.node_type == "BATTLE"

    # Critically damaged squad with KOs demotes all combat -> picks EVENT
    chosen_crit = choose_route_node(nodes, 30, cfg, avg_hp_pct=42, alive_count=4, squad_size=6, relic_count=0)
    assert chosen_crit is not None and chosen_crit.node_type == "EVENT"

    # Toggle OFF preserves original priority
    cfg_off = RouteConfig(priority=["RISKY_BATTLE", "BATTLE", "EVENT"], smart_risk_routing=False)
    chosen_off = choose_route_node(nodes, 62, cfg_off)
    assert chosen_off is not None and chosen_off.node_type == "RISKY_BATTLE"


def test_select_relic_uses_memorydb_offered_relics_without_ocr():
    clicks: list[tuple[int, int]] = []

    class _FakeInput:
        def click_client(self, _hwnd, pt, _client_size):
            clicks.append(pt)
            return True

    class _DummyLogger:
        def status(self, _msg: str) -> None:
            pass

        def debug(self, _msg: str) -> None:
            pass

        def update_panel(self, **_kw) -> None:
            pass

    cfg = AppConfig()
    cfg.relic_priority = ["NonExistentManualRelic"]
    runner = MazeRunner(cfg=cfg, window_ctrl=None, input_ctrl=_FakeInput(), ocr=None, logger=_DummyLogger())
    runner._tick_live_state = {
        "maze": {
            "phase": "RelicSelection",
            "offered_relics": [
                {"option_id": 1, "name": "Rusty Bolt", "description": "Minor trinket.", "rarity": 1},
                {"option_id": 2, "name": "Omega Blade", "description": "All allies +30% ATK and +20% Crit.", "rarity": 4},
                {"option_id": 3, "name": "Old Coin", "description": "Shiny.", "rarity": 1},
            ],
        }
    }

    res = runner._handle_select_relic(np.zeros((1013, 1920, 3), dtype=np.uint8), 1, (1920, 1013))
    assert "Omega Blade" in res
    assert "MemoryDB advisor=" in res
    assert clicks == [RELIC_CARD_BOXES[1].center]


def test_tuneup_phase_telemetry_exits_with_zero_tab_clicks_when_unaffordable():
    from muvluv_assist.config import TuneUpConfig, TuneUpRule
    from muvluv_assist.maze.tuneup import TuneUpSpender

    clicks: list[tuple[int, int]] = []

    class _FakeInput:
        def get_state(self):
            return {
                "maze": {
                    "phase": "TuneUp",
                    "ore": 80,
                    "tuneup_phase": {
                        "exchange_limits": [{"group_id": 1, "group_name": "Daily", "remaining_limit": 0}],
                        "min_option_cost": 150,
                        "affordable_count": 0,
                        "options_count": 12,
                    },
                }
            }

        def click_client(self, _hwnd, pt, _client_size):
            clicks.append(pt)
            return True

    class _DummyLogger:
        def status(self, _msg: str) -> None:
            pass

        def debug(self, _msg: str) -> None:
            pass

        def update_panel(self, **_kw) -> None:
            pass

    cfg = TuneUpConfig(
        enabled=True,
        use_tracker=False,
        sweep_type_gear_fallback=True,
        priority_queue=[TuneUpRule(tab="Type Gear", sub_tab="EN", item="EN Type Actuator")],
    )
    spender = TuneUpSpender(cfg=cfg, input_ctrl=_FakeInput(), ocr=None, logger=_DummyLogger())
    rem = spender.run_spend_session(1, (1920, 1013), lambda: np.zeros((1013, 1920, 3), dtype=np.uint8))
    assert rem == 80
    # Only 1 Done click — zero tab clicks, zero sweep clicks!
    assert len(clicks) == 1


def test_ui_graph_normalizes_1920x1080_buttons_without_double_scaling():
    from muvluv_assist.maze.ui_graph import resolve_ui_graph
    from muvluv_assist.win32.input import scale_client_point

    ui_payload = {
        "ok": True,
        "width": 1920,
        "height": 1080,
        "buttons": [
            {"x": 1720, "y": 995, "text": "Prepare", "name": "PreparationButton", "path": "MazeLobby/PreparationButton"},
            {"x": 1680, "y": 980, "text": "Next", "name": "Next Button", "path": "Result Navigation/Next Button"},
        ],
    }
    match = resolve_ui_graph(ui_payload)
    assert "prepare" in match.buttons
    # Canonical Y should be scaled down to 1920x1013 space (~933)
    canon_x, canon_y = match.buttons["prepare"]
    assert canon_x == 1720
    assert 932 <= canon_y <= 934
    # When click_client scales back to 1920x1080, it lands on the exact button center (1720, 995)
    click_x, click_y = scale_client_point(match.buttons["prepare"], (1920, 1080))
    assert click_x == 1720
    assert abs(click_y - 995) <= 1


def test_maze_runner_promotes_black_frame_unknown_via_direct_bridge_ui_graph():
    from PIL import Image
    from muvluv_assist.win32.window import WindowInfo

    clicks: list[tuple[int, int]] = []

    class _FakeWin:
        def find_window(self):
            return WindowInfo(hwnd=1, pid=100, title="Muv-Luv Girls Garden X", client_size=(1920, 1080), iconic=False, foreground=False)

        def capture_rgb(self, _hwnd):
            # Simulates DX11 borderless fullscreen PrintWindow returning a black frame
            return Image.new("RGB", (1920, 1080), (0, 0, 0))

    class _FakeBridge:
        def get_state(self):
            return {"ok": True, "maze": {"area": 90, "phase": "NoActiveMaze"}}

        def get_ui(self):
            return {
                "ok": True,
                "width": 1920,
                "height": 1080,
                "buttons": [
                    {"x": 1720, "y": 995, "text": "Prepare", "name": "PreparationButton", "path": "MazeLobby/PreparationButton"},
                ],
            }

        def click_client(self, _hwnd, pt, _client_size):
            clicks.append(pt)
            return True

    class _DummyLogger:
        def status(self, _msg: str) -> None:
            pass

        def debug(self, _msg: str) -> None:
            pass

        def update_panel(self, **_kw) -> None:
            pass

    class _DummyOcr:
        def read_text(self, _crop, **_kw):
            return ""

        def read_int(self, _crop, **_kw):
            return None

    cfg = AppConfig()
    cfg.start_area.mode = "current"
    runner = MazeRunner(cfg=cfg, window_ctrl=_FakeWin(), input_ctrl=_FakeBridge(), ocr=_DummyOcr(), logger=_DummyLogger())
    action = runner.step_once()
    assert runner.last_state.value == "LOBBY"
    assert "Prepare" in action
    assert len(clicks) == 1


def test_ui_graph_screen_width_height_normalizes_and_records_button_paths():
    from muvluv_assist.maze.ui_graph import resolve_ui_graph
    from muvluv_assist.win32.input import scale_client_point

    ui_payload = {
        "ok": True,
        "screen_width": 1920,
        "screen_height": 1080,
        "buttons": [
            {
                "x": 1720,
                "y": 995,
                "text": "Prepare",
                "name": "PreparationButton",
                "path": "MazeLobby/PreparationButton",
            },
        ],
    }
    match = resolve_ui_graph(ui_payload)
    assert "prepare" in match.buttons
    assert match.button_paths["prepare"] == "MazeLobby/PreparationButton"
    canon_x, canon_y = match.buttons["prepare"]
    assert canon_x == 1720
    assert 932 <= canon_y <= 934
    click_x, click_y = scale_client_point(match.buttons["prepare"], (1920, 1080))
    assert click_x == 1720
    assert abs(click_y - 995) <= 1


def test_maze_runner_handle_lobby_prefers_click_button_by_path():
    from muvluv_assist.maze.states import ScreenObservation, ScreenState
    from muvluv_assist.maze.ui_graph import resolve_ui_graph

    button_calls: list[tuple[str, tuple[int, int] | None, tuple[int, int] | None]] = []
    coord_calls: list[tuple[int, tuple[int, int], tuple[int, int]]] = []

    class _FakeBridge:
        def click_button(self, path, fallback_canonical_xy=None, client_size=None):
            button_calls.append((path, fallback_canonical_xy, client_size))
            return True

        def click_client(self, hwnd, pt, client_size):
            coord_calls.append((hwnd, pt, client_size))
            return True

    class _DummyLogger:
        def status(self, _msg: str) -> None:
            pass

        def debug(self, _msg: str) -> None:
            pass

        def update_panel(self, **_kw) -> None:
            pass

    cfg = AppConfig()
    cfg.start_area.mode = "current"
    runner = MazeRunner(cfg=cfg, window_ctrl=None, input_ctrl=_FakeBridge(), ocr=None, logger=_DummyLogger())
    runner._tick_ui_match = resolve_ui_graph(
        {
            "ok": True,
            "screen_width": 1920,
            "screen_height": 1080,
            "buttons": [
                {
                    "x": 1720,
                    "y": 995,
                    "text": "Prepare",
                    "name": "PreparationButton",
                    "path": "MazeLobby/PreparationButton",
                }
            ],
        }
    )
    obs = ScreenObservation(state=ScreenState.LOBBY, area=90)
    res = runner._handle_lobby(obs, hwnd=1, client_size=(1920, 1080), now=1.0, rgb_img=None)
    assert res == "Lobby -> Prepare"
    assert len(button_calls) == 1
    assert button_calls[0][0] == "MazeLobby/PreparationButton"
    assert button_calls[0][2] == (1920, 1080)
    assert coord_calls == []


def test_other_runners_promote_transition_black_frame_via_ui_graph():
    from PIL import Image
    from muvluv_assist.activities.runner import ExtracurricularRunner
    from muvluv_assist.exercises.runner import ExercisesRunner
    from muvluv_assist.simulation.runner import SimulationRunner
    from muvluv_assist.win32.window import WindowInfo

    class _DummyLogger:
        def status(self, _msg: str) -> None:
            pass

        def debug(self, _msg: str) -> None:
            pass

        def update_panel(self, **_kw) -> None:
            pass

    class _DummyOcr:
        def read_text(self, _crop, **_kw):
            return ""

        def read_int(self, _crop, **_kw):
            return None

    class _BlackWin:
        def find_window(self):
            return WindowInfo(
                hwnd=1,
                pid=100,
                title="Muv-Luv Girls Garden X",
                iconic=False,
                foreground=False,
                client_size=(1920, 1080),
            )

        def capture_rgb(self, _hwnd):
            return Image.new("RGB", (1920, 1080), (0, 0, 0))

    class _SimBridge:
        def __init__(self):
            self.clicks = []

        def get_state(self):
            return {"ok": True}

        def get_ui(self):
            return {
                "ok": True,
                "screen_width": 1920,
                "screen_height": 1080,
                "buttons": [
                    {
                        "x": 960,
                        "y": 540,
                        "text": "1",
                        "name": "Button Variant Attribute Aggressive",
                        "path": "SimHub/Button Variant Attribute Aggressive",
                    }
                ],
            }

        def click_client(self, hwnd, pt, client_size):
            self.clicks.append((hwnd, pt, client_size))
            return True

    cfg = AppConfig()
    cfg.simulation.tower = "aggressive"
    sim_bridge = _SimBridge()
    sim_runner = SimulationRunner(
        cfg=cfg,
        window_ctrl=_BlackWin(),
        input_ctrl=sim_bridge,
        ocr=_DummyOcr(),
        logger=_DummyLogger(),
        hotkey_checker=lambda _vk: False,
        sleep_fn=lambda _s: None,
    )
    sim_res = sim_runner.step_once()
    assert sim_runner.last_state.value == "SIM_HUB"
    assert sim_res == "Sim Hub -> aggressive"
    assert len(sim_bridge.clicks) == 1

    class _ExBridge(_SimBridge):
        def get_ui(self):
            return {
                "ok": True,
                "screen_width": 1920,
                "screen_height": 1080,
                "active_screen": "SchoolTacticalExercise",
                "buttons": [
                    {
                        "x": 1693,
                        "y": 880,
                        "text": "Ready",
                        "name": "Scale Button Variant Preparation",
                        "path": "SchoolTacticalExercise/Scale Button Variant Preparation",
                    }
                ],
            }

    ex_bridge = _ExBridge()
    ex_runner = ExercisesRunner(
        cfg=cfg,
        window_ctrl=_BlackWin(),
        input_ctrl=ex_bridge,
        ocr=_DummyOcr(),
        logger=_DummyLogger(),
        hotkey_checker=lambda _vk: False,
        sleep_fn=lambda _s: None,
    )
    ex_res = ex_runner.step_once()
    assert ex_runner.last_state.value == "EXERCISES"
    assert ex_res == "Exercises -> Ready"
    assert len(ex_bridge.clicks) == 1

    class _ActBridge(_SimBridge):
        def get_ui(self):
            return {
                "ok": True,
                "screen_width": 1920,
                "screen_height": 1080,
                "buttons": [
                    {
                        "x": 1294,
                        "y": 975,
                        "text": "Collect All",
                        "name": "Ok Button Variant",
                        "path": "VolunteerWindow/Ok Button Variant",
                    }
                ],
            }

    act_bridge = _ActBridge()
    act_runner = ExtracurricularRunner(
        cfg=cfg,
        window_ctrl=_BlackWin(),
        input_ctrl=act_bridge,
        ocr=_DummyOcr(),
        logger=_DummyLogger(),
        hotkey_checker=lambda _vk: False,
        sleep_fn=lambda _s: None,
    )
    act_res = act_runner.step_once()
    assert act_runner.last_state.value == "EXTRACURRICULAR"
    assert act_res == "Extracurricular -> Collect All"
    assert len(act_bridge.clicks) == 1


def test_maze_runner_logs_rate_limited_warn_on_missing_window_or_capture():
    from muvluv_assist.win32.window import WindowInfo

    statuses: list[str] = []

    class _RecordingLogger:
        def status(self, msg: str) -> None:
            statuses.append(msg)

        def debug(self, _msg: str) -> None:
            pass

        def update_panel(self, **_kw) -> None:
            pass

        def save_stall_frame(self, _img, _tag):
            from pathlib import Path
            return Path("stall.png")

    class _MissingWin:
        def find_window(self):
            return None

    cfg = AppConfig()
    cfg.runner.stall_timeout_sec = 999.0
    runner = MazeRunner(
        cfg=cfg,
        window_ctrl=_MissingWin(),
        input_ctrl=None,
        ocr=None,
        logger=_RecordingLogger(),
        hotkey_checker=lambda _vk: False,
        sleep_fn=lambda _s: None,
    )
    assert runner.step_once() == "WAIT"
    assert runner.step_once() == "WAIT"
    assert len([s for s in statuses if "[WARN]" in s and "not found" in s]) == 1

    statuses.clear()

    class _NoCaptureWin:
        def find_window(self):
            return WindowInfo(
                hwnd=1,
                pid=100,
                title="Muv-Luv",
                iconic=False,
                foreground=False,
                client_size=(1920, 1080),
            )

        def capture_rgb(self, _hwnd):
            return None

    runner2 = MazeRunner(
        cfg=cfg,
        window_ctrl=_NoCaptureWin(),
        input_ctrl=None,
        ocr=None,
        logger=_RecordingLogger(),
        hotkey_checker=lambda _vk: False,
        sleep_fn=lambda _s: None,
    )
    assert runner2.step_once() == "WAIT"
    assert runner2.step_once() == "WAIT"
    assert len([s for s in statuses if "[WARN]" in s and "capture" in s]) == 1
