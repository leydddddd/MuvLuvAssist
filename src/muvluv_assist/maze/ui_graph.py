"""Direct-Bridge Unity UI Navigation Graph & live button resolver."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from muvluv_assist.maze.states import ScreenState


@dataclass(frozen=True)
class UiNodeMatch:
    """Resolved screen state and live Unity button coordinates from `GET /ui`."""

    state: ScreenState | None
    buttons: dict[str, tuple[int, int]] = field(default_factory=dict)
    raw_by_text: dict[str, tuple[int, int]] = field(default_factory=dict)


def resolve_ui_graph(
    ui_payload: dict[str, Any] | None,
    state_payload: dict[str, Any] | None = None,
) -> UiNodeMatch:
    """Map a live `GET /ui` (+ optional `GET /state`) snapshot onto Maze Dive UI nodes."""
    if not isinstance(ui_payload, dict) or not ui_payload.get("ok"):
        return UiNodeMatch(state=None)

    btns = ui_payload.get("buttons") or []
    by_text: dict[str, tuple[int, int]] = {}
    mapped: dict[str, tuple[int, int]] = {}
    has_modal = False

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

        if "modalframe" in path or "rewardmodalwindow" in path or "dialogclosebutton" in name:
            has_modal = True

        if txt and txt not in by_text:
            by_text[txt] = (x, y)

        if txt == "prepare" or "preparationbutton" in path:
            mapped.setdefault("prepare", (x, y))
        elif txt == "explore":
            mapped.setdefault("explore", (x, y))
        elif txt == "skip":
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
        elif txt == "next":
            mapped.setdefault("next", (x, y))
        elif txt == "quest" or "questbutton" in name:
            mapped.setdefault("quest_tab", (x, y))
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

    if "popup_close" not in mapped and "close_x" in mapped:
        mapped["popup_close"] = mapped["close_x"]

    in_battle = bool((state_payload or {}).get("in_battle", False))
    active_screen = str(ui_payload.get("active_screen") or "").lower()

    inferred_state: ScreenState | None = None
    if has_modal and ("popup_close" in mapped or "close_x" in mapped):
        inferred_state = ScreenState.PROMO_POPUP
    elif "prepare" in mapped:
        inferred_state = ScreenState.LOBBY
    elif "explore" in mapped:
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
    elif in_battle or "skip" in mapped or active_screen == "battle":
        inferred_state = ScreenState.COMBAT
    elif "popup_close" in mapped and "next" not in mapped:
        inferred_state = ScreenState.PROMO_POPUP

    return UiNodeMatch(state=inferred_state, buttons=mapped, raw_by_text=by_text)
