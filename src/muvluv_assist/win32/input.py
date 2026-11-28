"""Background-safe input controllers (fg_flash SendInput and dry-run logger)."""

from __future__ import annotations

import time
from typing import Protocol

from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.win32.window import INPUT, CtypesWin32Api, InputApi

DEFAULT_CANONICAL_SIZE: tuple[int, int] = (1920, 1013)


def scale_client_point(
    canonical_xy: tuple[int, int],
    client_size: tuple[int, int],
    canonical_size: tuple[int, int] = DEFAULT_CANONICAL_SIZE,
) -> tuple[int, int]:
    """Scale canonical coordinates proportionally to `client_size` and clamp in-bounds."""
    client_w, client_h = int(client_size[0]), int(client_size[1])
    canon_w, canon_h = int(canonical_size[0]), int(canonical_size[1])
    if client_w <= 0 or client_h <= 0:
        raise ValueError(f"client_size dimensions must be positive, got {client_size!r}")
    if canon_w <= 0 or canon_h <= 0:
        raise ValueError(f"canonical_size dimensions must be positive, got {canonical_size!r}")

    scaled_x = int(canonical_xy[0] * client_w / canon_w)
    scaled_y = int(canonical_xy[1] * client_h / canon_h)
    clamped_x = max(0, min(scaled_x, client_w - 1))
    clamped_y = max(0, min(scaled_y, client_h - 1))
    return (clamped_x, clamped_y)


def _is_cooldown_active(
    last_click_time: float | None,
    cooldown_sec: float,
    now: float,
) -> bool:
    """Return True when a previous click occurred within `cooldown_sec`."""
    return (
        last_click_time is not None
        and cooldown_sec > 0.0
        and (now - last_click_time) < cooldown_sec
    )


class InputController(Protocol):
    """Protocol for client-coordinate click delivery backends."""

    def click_client(
        self,
        hwnd: int,
        canonical_xy: tuple[int, int],
        client_size: tuple[int, int],
    ) -> bool: ...


class FgFlashInputController:
    """Delivers Unity-compatible clicks via brief foreground flash + SendInput."""

    def __init__(
        self,
        cooldown_sec: float,
        mouse_down_ms: int,
        api: InputApi | None = None,
        canonical_size: tuple[int, int] = DEFAULT_CANONICAL_SIZE,
        pre_click_settle_ms: int = 35,
        post_click_settle_ms: int = 35,
    ) -> None:
        if cooldown_sec < 0:
            raise ValueError("cooldown_sec must be non-negative")
        if mouse_down_ms < 0:
            raise ValueError("mouse_down_ms must be non-negative")
        if pre_click_settle_ms < 0:
            raise ValueError("pre_click_settle_ms must be non-negative")
        if post_click_settle_ms < 0:
            raise ValueError("post_click_settle_ms must be non-negative")

        self.cooldown_sec = float(cooldown_sec)
        self.mouse_down_ms = int(mouse_down_ms)
        self.canonical_size = canonical_size
        self.pre_click_settle_ms = int(pre_click_settle_ms)
        self.post_click_settle_ms = int(post_click_settle_ms)
        self._api: InputApi = api if api is not None else CtypesWin32Api()
        self._last_click_time: float | None = None

    def click_client(
        self,
        hwnd: int,
        canonical_xy: tuple[int, int],
        client_size: tuple[int, int],
    ) -> bool:
        """Click scaled canonical point on `hwnd`, enforcing cooldown and restoring focus/cursor."""
        now = time.monotonic()
        if _is_cooldown_active(self._last_click_time, self.cooldown_sec, now):
            return False

        client_xy = scale_client_point(canonical_xy, client_size, self.canonical_size)
        screen_xy = self._api.client_to_screen(hwnd, client_xy)

        prev_fg = self._api.get_foreground()
        already_fg = prev_fg == hwnd
        prev_cursor: tuple[int, int] | None = None
        try:
            prev_cursor = self._api.get_cursor_pos()
            if not already_fg:
                self._api.attach_set_foreground(hwnd)
            self._api.set_cursor_pos(screen_xy)
            if self.pre_click_settle_ms > 0:
                time.sleep(self.pre_click_settle_ms / 1000.0)
            self._api.send_left_click(self.mouse_down_ms)
            if self.post_click_settle_ms > 0:
                time.sleep(self.post_click_settle_ms / 1000.0)
            self._last_click_time = time.monotonic()
            return True
        finally:
            try:
                if prev_fg and not already_fg:
                    self._api.restore_foreground(prev_fg)
            finally:
                if prev_cursor is not None:
                    self._api.set_cursor_pos(prev_cursor)


class DryRunInputController:
    """Logs planned scaled client clicks without injecting Win32 input."""

    def __init__(
        self,
        logger: AssistLogger,
        cooldown_sec: float = 0.0,
        canonical_size: tuple[int, int] = DEFAULT_CANONICAL_SIZE,
    ) -> None:
        if cooldown_sec < 0:
            raise ValueError("cooldown_sec must be non-negative")

        self._logger = logger
        self.cooldown_sec = float(cooldown_sec)
        self.canonical_size = canonical_size
        self._last_click_time: float | None = None

    def click_client(
        self,
        hwnd: int,
        canonical_xy: tuple[int, int],
        client_size: tuple[int, int],
    ) -> bool:
        """Record scaled client coordinates for `canonical_xy` without moving cursor/focus."""
        now = time.monotonic()
        if _is_cooldown_active(self._last_click_time, self.cooldown_sec, now):
            return False

        client_xy = scale_client_point(canonical_xy, client_size, self.canonical_size)
        self._logger.status(
            f"[DRY-RUN] Planned click hwnd={hwnd} canonical={canonical_xy} "
            f"client={client_xy} size={client_size}"
        )
        self._last_click_time = now
        return True


__all__ = [
    "DEFAULT_CANONICAL_SIZE",
    "DryRunInputController",
    "FgFlashInputController",
    "INPUT",
    "InputController",
    "scale_client_point",
]
