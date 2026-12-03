"""Direct-Bridge Unity UI Navigation Graph & live button resolver."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from muvluv_assist.maze.states import ScreenState


_SIM_TOWER_BUTTON_NAMES: dict[str, str] = {
    "button variant attribute all": "all_attributes",
    "button variant attribute aggressive": "aggressive",
    "button variant attribute smart": "smart",
    "button variant attribute shy": "shy",
    "button variant attribute cute": "cute",
}


@dataclass(frozen=True)
class UiNodeMatch:
    """Resolved screen state and live Unity button coordinates from `GET /ui`."""

    state: ScreenState | None
    buttons: dict[str, tuple[int, int]] = field(default_factory=dict)
    raw_by_text: dict[str, tuple[int, int]] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


def resolve_ui_graph(
    ui_payload: dict[str, Any] | None,
    state_payload: dict[str, Any] | None = None,
) -> UiNodeMatch:
    """Map a live `GET /ui` (+ optional `GET /state`) snapshot onto Maze & Simulation UI nodes."""
    if not isinstance(ui_payload, dict) or not ui_payload.get("ok"):
        return UiNodeMatch(state=None)

    btns = ui_payload.get("buttons") or []
    by_text: dict[str, tuple[int, int]] = {}
    mapped: dict[str, tuple[int, int]] = {}
    sim_tower_stages: dict[str, int] = {}
    sim_stages: list[int] = []
    has_modal = False
    has_auto_party = False
    has_result_nav = False

    for b in btns:
        if not isinstance(b, dict):
            continue
        x = b.get("x")
        y = b.get("y")
        if not isinstance(x, int) or not isinstance(y, int):
            continue
        txt = str(b.get("text") or "").strip().lower()
        name = str(b.get("name") or "").strip().lower()
        path = str(b.get("path") or "").strip().lower()

        if "autopartywindow" in path or "autopartymodalframe" in path:
            has_auto_party = True
        elif "modalframe" in path or "rewardmodalwindow" in path or "dialogclosebutton" in name:
            has_modal = True
        if "result navigation" in path:
            has_result_nav = True

        if txt and txt not in by_text:
            by_text[txt] = (x, y)

        if name in _SIM_TOWER_BUTTON_NAMES:
            tower_key = _SIM_TOWER_BUTTON_NAMES[name]
            mapped.setdefault(f"sim_tower_{tower_key}", (x, y))
            if txt.isdigit():
                sim_tower_stages[tower_key] = int(txt)
        elif "simulatestageselectioncell" in name and txt.isdigit():
            sim_stages.append(int(txt))
        elif txt == "ready" or "preparation scale button" in name:
            mapped.setdefault("sim_ready", (x, y))
        elif txt == "deploy" or "sortie scale button" in name:
            mapped.setdefault("sim_deploy", (x, y))
        elif txt == "auto" or "autopartybutton" in name:
            mapped.setdefault("sim_auto", (x, y))
        elif "iconcontainer/image (1)/scale button" in path:
            mapped.setdefault("auto_attack", (x, y))
        elif "iconcontainer/image (2)/scale button" in path:
            mapped.setdefault("auto_defense", (x, y))
        elif "iconcontainer/image (3)/scale button" in path:
            mapped.setdefault("auto_balance", (x, y))
        elif "autopartywindow" in path and "checkboxbutton" in name:
            mapped.setdefault("auto_memory_checkbox", (x, y))
        elif txt == "cancel" and "cancel button variant" in name:
            mapped.setdefault("auto_cancel", (x, y))
        elif txt == "prepare" or "preparationbutton" in path:
            mapped.setdefault("prepare", (x, y))
        elif txt == "explore":
            mapped.setdefault("explore", (x, y))
        elif txt == "skip" or name == "skip button" or "navigation hud/skip button" in path:
            mapped.setdefault("skip", (x, y))
        elif txt == "select route":
            mapped.setdefault("select_route", (x, y))
        elif txt == "take ore":
            mapped.setdefault("take_ore", (x, y))
        elif txt == "rest" and ("rest" in name or "rest" in path):
            mapped.setdefault("rest", (x, y))
        elif txt == "leave":
            mapped.setdefault("leave", (x, y))
        elif txt == "done":
            mapped.setdefault("done", (x, y))
        elif txt == "next" or name == "next button":
            mapped.setdefault("next", (x, y))
        elif "result navigation/home button" in path:
            mapped.setdefault("result_home", (x, y))
        elif name == "backbutton" or "headerui/lefttop/title/backbutton" in path:
            mapped.setdefault("back", (x, y))
        elif txt == "quest" or "questbutton" in name:
            mapped.setdefault("quest_tab", (x, y))
        elif txt == "simulate battle":
            mapped.setdefault("simulate_battle", (x, y))
        elif txt in ("close", "ok"):
            mapped.setdefault("popup_close", (x, y))
        elif "dialogclosebutton" in name:
            mapped.setdefault("close_x", (x, y))
        elif ("left" in name or "prev" in name) and (
            "arrow" in name or "area" in path or "lobby" in path or "select" in path
        ):
            mapped.setdefault("arrow_left", (x, y))
        elif "right" in name and (
            "arrow" in name or "area" in path or "lobby" in path or "select" in path
        ):
            mapped.setdefault("arrow_right", (x, y))

    if has_auto_party:
        has_modal = False

    if "popup_close" not in mapped and "close_x" in mapped and not has_auto_party:
        mapped["popup_close"] = mapped["close_x"]

    metadata: dict[str, Any] = {}
    if sim_tower_stages:
        metadata["sim_tower_stages"] = sim_tower_stages
    if sim_stages:
        metadata["sim_stages"] = sorted(sim_stages)

    in_battle = bool((state_payload or {}).get("in_battle", False))
    active_screen = str(ui_payload.get("active_screen") or "").lower()

    inferred_state: ScreenState | None = None
    if has_modal and ("popup_close" in mapped or "close_x" in mapped):
        inferred_state = ScreenState.PROMO_POPUP
    elif any(k.startswith("sim_tower_") for k in mapped):
        inferred_state = ScreenState.SIM_HUB
    elif "sim_ready" in mapped:
        inferred_state = ScreenState.SIM_STAGE
    elif "prepare" in mapped:
        inferred_state = ScreenState.LOBBY
    elif "explore" in mapped or "sim_deploy" in mapped or has_auto_party:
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
    elif has_result_nav and "next" in mapped:
        inferred_state = None
    elif in_battle or "skip" in mapped or active_screen == "battle":
        inferred_state = ScreenState.COMBAT
    elif "popup_close" in mapped and "next" not in mapped:
        inferred_state = ScreenState.PROMO_POPUP

    return UiNodeMatch(
        state=inferred_state,
        buttons=mapped,
        raw_by_text=by_text,
        metadata=metadata,
    )
