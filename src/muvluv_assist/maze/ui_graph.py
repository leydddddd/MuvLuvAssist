"""Direct-Bridge Unity UI Navigation Graph & live button resolver."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from muvluv_assist.maze.states import ScreenState
from muvluv_assist.vision.roi import CANONICAL_SIZE


_SIM_TOWER_BUTTON_NAMES: dict[str, str] = {
    "button variant attribute all": "all_attributes",
    "button variant attribute aggressive": "aggressive",
    "button variant attribute smart": "smart",
    "button variant attribute shy": "shy",
    "button variant attribute cute": "cute",
}

_VOLUNTEER_CARD_RE = re.compile(r"volunteerscrollview[^/]*/content/[^/]+/button$")


@dataclass(frozen=True)
class UiNodeMatch:
    """Resolved screen state and live Unity button coordinates from `GET /ui`."""

    state: ScreenState | None
    buttons: dict[str, tuple[int, int]] = field(default_factory=dict)
    raw_by_text: dict[str, tuple[int, int]] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    button_paths: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class _UiContext:
    """Order-independent window flags extracted before mapping button roles."""

    has_auto_party: bool
    has_volunteer_window: bool
    has_volunteer_bulk: bool
    has_idle_activity: bool
    has_reward_modal: bool
    has_modal: bool
    has_result_nav: bool
    has_exercises_ui: bool
    has_maze_mode_window: bool


def _parse_int_text(txt: str) -> int | None:
    digits = txt.replace(",", "")
    return int(digits) if digits.isdigit() else None


def _extract_entries_and_context(
    btns: list[Any],
    screen_size: tuple[int, int] | None = None,
) -> tuple[list[tuple[int, int, str, str, str, str]], _UiContext]:
    entries: list[tuple[int, int, str, str, str, str]] = []
    has_auto_party = False
    has_volunteer_window = False
    has_volunteer_bulk = False
    has_idle_activity = False
    has_reward_modal = False
    has_raw_modal = False
    has_result_nav = False
    has_exercises_ui = False
    has_maze_mode_window = False

    scale_x = 1.0
    scale_y = 1.0
    if (
        screen_size is not None
        and screen_size[0] > 0
        and screen_size[1] > 0
        and screen_size != CANONICAL_SIZE
    ):
        scale_x = CANONICAL_SIZE[0] / float(screen_size[0])
        scale_y = CANONICAL_SIZE[1] / float(screen_size[1])

    for b in btns:
        if not isinstance(b, dict):
            continue
        x = b.get("x")
        y = b.get("y")
        if not isinstance(x, int) or not isinstance(y, int):
            continue
        if scale_x != 1.0 or scale_y != 1.0:
            x = int(round(x * scale_x))
            y = int(round(y * scale_y))
        txt = str(b.get("text") or "").strip().lower()
        name = str(b.get("name") or "").strip().lower()
        raw_path = str(b.get("path") or "").strip()
        path = raw_path.lower()
        entries.append((x, y, txt, name, path, raw_path))

        if "autopartywindow" in path or "autopartymodalframe" in path:
            has_auto_party = True
        if "volunteerbulkactivitywindow" in path:
            has_volunteer_bulk = True
        elif "volunteerwindow" in path or "volunteerscrollview" in path:
            has_volunteer_window = True
        if "idleactivitywindow" in path or "idleactivitymodalframe" in path:
            has_idle_activity = True
        if "mazetopwindow" in path:
            has_maze_mode_window = True
        if "rewardmodalwindow" in path:
            has_reward_modal = True
        elif "modalframe" in path or "dialogclosebutton" in name:
            has_raw_modal = True
        if "result navigation" in path:
            has_result_nav = True
        if "schooltacticalexercise" in path or name in (
            "scale button variant preparation",
            "scale button variant exchange",
            "scale button variant ranking",
        ):
            has_exercises_ui = True

    # Volunteer, VolunteerBulk, IdleActivity, AutoParty, and MazeTopWindow all contain
    # ModalFrame / DialogCloseButton nodes; never classify them as PROMO_POPUP
    # unless an actual RewardModalWindow sits on top.
    is_non_promo_window = (
        has_auto_party
        or has_volunteer_window
        or has_volunteer_bulk
        or has_idle_activity
        or has_maze_mode_window
    )
    ctx = _UiContext(
        has_auto_party=has_auto_party,
        has_volunteer_window=has_volunteer_window,
        has_volunteer_bulk=has_volunteer_bulk,
        has_idle_activity=has_idle_activity,
        has_reward_modal=has_reward_modal,
        has_modal=has_reward_modal or (has_raw_modal and not is_non_promo_window),
        has_result_nav=has_result_nav,
        has_exercises_ui=has_exercises_ui,
        has_maze_mode_window=has_maze_mode_window,
    )
    return entries, ctx


def resolve_ui_graph(
    ui_payload: dict[str, Any] | None,
    state_payload: dict[str, Any] | None = None,
) -> UiNodeMatch:
    """Map a live `GET /ui` (+ optional `GET /state`) snapshot onto UI nodes."""
    if not isinstance(ui_payload, dict) or not ui_payload.get("ok"):
        return UiNodeMatch(state=None)

    btns = ui_payload.get("buttons") or []
    sw = ui_payload.get("screen_width") or ui_payload.get("width")
    sh = ui_payload.get("screen_height") or ui_payload.get("height")
    screen_size = (
        (int(sw), int(sh))
        if isinstance(sw, int)
        and not isinstance(sw, bool)
        and isinstance(sh, int)
        and not isinstance(sh, bool)
        and sw > 0
        and sh > 0
        else None
    )
    entries, ctx = _extract_entries_and_context(btns, screen_size=screen_size)

    by_text: dict[str, tuple[int, int]] = {}
    mapped: dict[str, tuple[int, int]] = {}
    button_paths: dict[str, str] = {}

    def _set_btn(key: str, pt: tuple[int, int], raw_path: str) -> None:
        mapped[key] = pt
        if raw_path:
            button_paths[key] = raw_path
        else:
            button_paths.pop(key, None)

    def _setdefault_btn(key: str, pt: tuple[int, int], raw_path: str) -> None:
        if key not in mapped:
            mapped[key] = pt
            if raw_path:
                button_paths[key] = raw_path

    sim_tower_stages: dict[str, int] = {}
    sim_stages: list[int] = []
    volunteer_cards_count = 0
    volunteer_refresh_cost: int | None = None
    idle_time_saving_cost: int | None = None

    for x, y, txt, name, path, raw_path in entries:
        if txt and txt not in by_text:
            by_text[txt] = (x, y)

        if _VOLUNTEER_CARD_RE.search(path):
            volunteer_cards_count += 1

        is_reward_btn = "rewardmodalwindow" in path
        is_bulk_btn = "volunteerbulkactivitywindow" in path
        is_volunteer_btn = (not is_bulk_btn) and (
            "volunteerwindow" in path or "volunteerscrollview" in path
        )
        is_idle_btn = "idleactivitywindow" in path or "idleactivitymodalframe" in path

        if name in _SIM_TOWER_BUTTON_NAMES:
            tower_key = _SIM_TOWER_BUTTON_NAMES[name]
            _setdefault_btn(f"sim_tower_{tower_key}", (x, y), raw_path)
            if txt.isdigit():
                sim_tower_stages[tower_key] = int(txt)
        elif "simulatestageselectioncell" in name and txt.isdigit():
            sim_stages.append(int(txt))
        elif name == "scale button variant preparation" or (
            ctx.has_exercises_ui and txt == "ready"
        ):
            _setdefault_btn("exercises_ready", (x, y), raw_path)
        elif name == "scale button variant exchange" or (
            ctx.has_exercises_ui and txt == "exchange"
        ):
            _setdefault_btn("exercises_exchange", (x, y), raw_path)
        elif name == "scale button variant ranking" or "scale button variant ranking" in path:
            _setdefault_btn("exercises_ranking", (x, y), raw_path)
        elif "center/middleright/container/rightarrow" in path or (
            ctx.has_exercises_ui and name == "rightarrow"
        ):
            _setdefault_btn("exercises_right_arrow", (x, y), raw_path)
        elif "preparation scale button" in name or (txt == "ready" and not ctx.has_exercises_ui):
            _setdefault_btn("sim_ready", (x, y), raw_path)
        elif txt == "explore":
            _setdefault_btn("explore", (x, y), raw_path)
        elif txt == "deploy" or "sortie scale button" in name:
            _setdefault_btn("sim_deploy", (x, y), raw_path)
        elif txt == "auto" or "autopartybutton" in name:
            _setdefault_btn("sim_auto", (x, y), raw_path)
        elif "iconcontainer/image (1)/scale button" in path:
            _setdefault_btn("auto_attack", (x, y), raw_path)
        elif "iconcontainer/image (2)/scale button" in path:
            _setdefault_btn("auto_defense", (x, y), raw_path)
        elif "iconcontainer/image (3)/scale button" in path:
            _setdefault_btn("auto_balance", (x, y), raw_path)
        elif "autopartywindow" in path and "checkboxbutton" in name:
            _setdefault_btn("auto_memory_checkbox", (x, y), raw_path)
        elif txt == "cancel" and "cancel button variant" in name:
            _setdefault_btn("auto_cancel", (x, y), raw_path)
        elif name == "mining" or "questtop/container/mining" in path:
            _setdefault_btn("quest_extracurricular", (x, y), raw_path)
        elif name == "tacticexercises" or "questtop/container/tacticexercises" in path:
            _setdefault_btn("quest_exercises", (x, y), raw_path)
        elif (
            name == "idleactivitybutton variant"
            or "idleactivitybuttoncontainer/idleactivitybutton" in path
        ):
            _setdefault_btn("home_idle_activity", (x, y), raw_path)
        elif "result navigation/home button" in path:
            _setdefault_btn("result_home", (x, y), raw_path)
        elif name == "homebutton" or "footerframe/homebuttoncontainer/homebutton" in path:
            _setdefault_btn("home_tab", (x, y), raw_path)
        elif txt == "collect all" or (is_volunteer_btn and name == "ok button variant"):
            _setdefault_btn("volunteer_collect_all", (x, y), raw_path)
        elif txt == "do all" or (is_volunteer_btn and name == "custom first button"):
            _setdefault_btn("volunteer_do_all", (x, y), raw_path)
        elif (
            name == "scale button variant update"
            or "updatecontainer/scale button variant update" in path
        ):
            _setdefault_btn("volunteer_refresh", (x, y), raw_path)
            parsed = _parse_int_text(txt)
            if parsed is not None:
                volunteer_refresh_cost = parsed
        elif is_bulk_btn and txt == "ok":
            _set_btn("volunteer_bulk_ok", (x, y), raw_path)
        elif is_bulk_btn and txt == "close":
            _set_btn("volunteer_bulk_cancel", (x, y), raw_path)
        elif ctx.has_volunteer_bulk and not is_reward_btn and not is_volunteer_btn and txt == "ok":
            _setdefault_btn("volunteer_bulk_ok", (x, y), raw_path)
        elif (
            ctx.has_volunteer_bulk and not is_reward_btn and not is_volunteer_btn and txt == "close"
        ):
            _setdefault_btn("volunteer_bulk_cancel", (x, y), raw_path)
        elif (
            is_volunteer_btn
            or (
                ctx.has_volunteer_window
                and not ctx.has_volunteer_bulk
                and not ctx.has_reward_modal
                and not is_reward_btn
            )
        ) and txt == "close":
            _setdefault_btn("volunteer_close", (x, y), raw_path)
        elif name == "receive button variant" or (
            (is_idle_btn or (ctx.has_idle_activity and not is_reward_btn)) and txt == "collect"
        ):
            _setdefault_btn("idle_collect", (x, y), raw_path)
        elif name == "timesaving button variant" or "timesaving button variant" in path:
            _setdefault_btn("idle_time_saving", (x, y), raw_path)
            parsed = _parse_int_text(txt)
            if parsed is not None:
                idle_time_saving_cost = parsed
        elif (
            is_idle_btn
            or (ctx.has_idle_activity and not ctx.has_reward_modal and not is_reward_btn)
        ) and txt == "close":
            _setdefault_btn("idle_close", (x, y), raw_path)
        elif txt == "prepare" or "preparationbutton" in path:
            _setdefault_btn("prepare", (x, y), raw_path)
        elif txt == "skip" or name == "skip button" or "navigation hud/skip button" in path:
            _setdefault_btn("skip", (x, y), raw_path)
        elif txt == "select route":
            _setdefault_btn("select_route", (x, y), raw_path)
        elif txt == "take ore":
            _setdefault_btn("take_ore", (x, y), raw_path)
        elif txt == "rest" and ("rest" in name or "rest" in path):
            _setdefault_btn("rest", (x, y), raw_path)
        elif txt == "leave":
            _setdefault_btn("leave", (x, y), raw_path)
        elif txt == "done":
            _setdefault_btn("done", (x, y), raw_path)
        elif txt == "next" or name == "next button":
            _setdefault_btn("next", (x, y), raw_path)
        elif name == "backbutton" or "headerui/lefttop/title/backbutton" in path:
            _setdefault_btn("back", (x, y), raw_path)
        elif txt == "quest" or "questbutton" in name:
            _setdefault_btn("quest_tab", (x, y), raw_path)
        elif (
            txt == "simulate battle"
            or name == "simulate"
            or "questtop/container/simulate" in path
        ):
            _setdefault_btn("simulate_battle", (x, y), raw_path)
        elif (
            txt == "maze dive"
            or "mazedive" in name
            or name == "maze"
            or "questtop/container/maze" in path
        ):
            _setdefault_btn("maze_dive", (x, y), raw_path)
        elif (
            "mazetopwindow" in path
            and ("normal" in txt or "normal" in name or "normal" in path)
        ) or (ctx.has_maze_mode_window and txt == "normal"):
            _setdefault_btn("maze_mode_normal", (x, y), raw_path)
        elif is_reward_btn and txt in ("close", "ok"):
            _set_btn("popup_close", (x, y), raw_path)
        elif txt in ("close", "ok"):
            _setdefault_btn("popup_close", (x, y), raw_path)
        elif "dialogclosebutton" in name:
            _setdefault_btn("close_x", (x, y), raw_path)
        elif ("left" in name or "prev" in name) and (
            "arrow" in name or "area" in path or "lobby" in path or "select" in path
        ):
            _setdefault_btn("arrow_left", (x, y), raw_path)
        elif "right" in name and (
            "arrow" in name or "area" in path or "lobby" in path or "select" in path
        ):
            _setdefault_btn("arrow_right", (x, y), raw_path)

    if "close_x" in mapped:
        close_pt = mapped["close_x"]
        close_path = button_paths.get("close_x", "")
        if ctx.has_reward_modal:
            _setdefault_btn("popup_close", close_pt, close_path)
        elif ctx.has_volunteer_window or ctx.has_volunteer_bulk:
            _setdefault_btn("volunteer_close", close_pt, close_path)
        elif ctx.has_idle_activity:
            _setdefault_btn("idle_close", close_pt, close_path)
        elif not ctx.has_auto_party:
            _setdefault_btn("popup_close", close_pt, close_path)

    metadata: dict[str, Any] = {}
    if sim_tower_stages:
        metadata["sim_tower_stages"] = sim_tower_stages
    if sim_stages:
        metadata["sim_stages"] = sorted(sim_stages)
    if ctx.has_volunteer_window:
        metadata["volunteer_cards_count"] = volunteer_cards_count
    if volunteer_refresh_cost is not None:
        metadata["volunteer_refresh_cost"] = volunteer_refresh_cost
    if idle_time_saving_cost is not None:
        metadata["idle_time_saving_cost"] = idle_time_saving_cost

    in_battle = bool((state_payload or {}).get("in_battle", False))
    active_screen = str(ui_payload.get("active_screen") or "").lower()

    inferred_state: ScreenState | None = None
    if ctx.has_modal and ("popup_close" in mapped or "close_x" in mapped):
        inferred_state = ScreenState.PROMO_POPUP
    elif (
        ctx.has_volunteer_bulk
        or ctx.has_volunteer_window
        or "volunteer_collect_all" in mapped
        or "volunteer_do_all" in mapped
        or "volunteer_bulk_ok" in mapped
    ):
        inferred_state = ScreenState.EXTRACURRICULAR
    elif ctx.has_idle_activity or "idle_collect" in mapped or "idle_time_saving" in mapped:
        inferred_state = ScreenState.IDLE_ACTIVITY
    elif ctx.has_exercises_ui or "exercises_ready" in mapped or "exercises_exchange" in mapped:
        inferred_state = ScreenState.EXERCISES
    elif any(k.startswith("sim_tower_") for k in mapped):
        inferred_state = ScreenState.SIM_HUB
    elif "sim_ready" in mapped:
        inferred_state = ScreenState.SIM_STAGE
    elif "prepare" in mapped:
        inferred_state = ScreenState.LOBBY
    elif "explore" in mapped or "sim_deploy" in mapped or ctx.has_auto_party:
        inferred_state = ScreenState.QUEST_PREP
    elif "select_route" in mapped:
        inferred_state = ScreenState.SELECT_ROUTE
    elif "done" in mapped and any(t in by_text for t in ("daily", "mining", "artifacts", "type gear")):
        inferred_state = ScreenState.TUNE_UP
    elif "take_ore" in mapped:
        inferred_state = ScreenState.EVENT
    elif "rest" in mapped:
        inferred_state = ScreenState.REST
    elif "leave" in mapped:
        inferred_state = ScreenState.SHOP
    elif ctx.has_result_nav and "next" in mapped:
        outcome = str((state_payload or {}).get("last_battle_outcome") or "").strip().lower()
        if outcome == "victory":
            inferred_state = ScreenState.VICTORY
        elif outcome == "defeat":
            inferred_state = ScreenState.DEFEAT
        else:
            inferred_state = None
    elif (maze_phase := str(((state_payload or {}).get("maze") or {}).get("phase") or "")) in (
        "RelicSelection",
        "RouteSelection",
        "SearchResults",
        "TuneUp",
        "EncounterDecision",
        "EncounterOutcome",
        "Shop",
    ):
        _maze_phase_states = {
            "RelicSelection": ScreenState.SELECT_RELIC,
            "RouteSelection": ScreenState.SELECT_ROUTE,
            "SearchResults": ScreenState.SEARCH_RESULTS,
            "TuneUp": ScreenState.TUNE_UP,
            "EncounterDecision": ScreenState.EVENT,
            "EncounterOutcome": ScreenState.EVENT,
            "Shop": ScreenState.SHOP,
        }
        inferred_state = _maze_phase_states[maze_phase]
    elif "skip" in mapped or (
        (in_battle or active_screen == "battle")
        and not (state_payload or {}).get("last_battle_outcome")
    ):
        inferred_state = ScreenState.COMBAT
    elif (
        "quest_extracurricular" in mapped
        or "quest_exercises" in mapped
        or "home_idle_activity" in mapped
        or "simulate_battle" in mapped
        or "maze_dive" in mapped
        or ctx.has_maze_mode_window
        or "maze_mode_normal" in mapped
    ):
        inferred_state = ScreenState.OUTSIDE_MAZE
    elif "popup_close" in mapped and "next" not in mapped:
        inferred_state = ScreenState.PROMO_POPUP

    return UiNodeMatch(
        state=inferred_state,
        buttons=mapped,
        raw_by_text=by_text,
        metadata=metadata,
        button_paths=button_paths,
    )
