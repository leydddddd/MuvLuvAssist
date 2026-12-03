"""Streamable HTTP MCP server exposing desktop game capture/click tools to Antigravity."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import time
from typing import Any

from mcp.server.mcpserver import MCPServer
import uvicorn

from muvluv_assist.config import AppConfig, load_config
from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.maze.runner import MazeRunner
from muvluv_assist.maze.states import ScreenState, classify_screen
from muvluv_assist.maze.tuneup import TuneUpSpender, _detect_active_tab
from muvluv_assist.paths import default_config_path, default_log_dir
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.vision.roi import Box, crop_canonical, pil_to_bgr
from muvluv_assist.win32.input import DryRunInputController, FgFlashInputController, InputController
from muvluv_assist.win32.window import GameWindowController


def _safe_capture_name(name: str) -> str:
    cleaned = Path(name).name.strip() or "latest.png"
    if not cleaned.lower().endswith(".png"):
        cleaned += ".png"
    return cleaned


class MuvLuvDesktopBridge:
    """Wraps window capture, `fg_flash` input, OCR, and `MazeRunner` for MCP tools."""

    def __init__(
        self,
        cfg: AppConfig,
        *,
        window_ctrl: GameWindowController | None = None,
        input_ctrl: InputController | None = None,
        ocr: OcrEngine | None = None,
        capture_dir: Path = Path("logs/mcp_captures"),
        log_dir: Path = Path("logs"),
    ) -> None:
        self.cfg = cfg
        self.window_ctrl = window_ctrl or GameWindowController(cfg.window)
        self.input_ctrl = input_ctrl or FgFlashInputController(
            cooldown_sec=cfg.window.click_cooldown_sec,
            mouse_down_ms=cfg.window.mouse_down_ms,
            canonical_size=cfg.window.canonical_size,
            pre_click_settle_ms=cfg.window.pre_click_settle_ms,
            post_click_settle_ms=cfg.window.post_click_settle_ms,
        )
        self.ocr = ocr or OcrEngine()
        self.capture_dir = Path(capture_dir)
        self.capture_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir = Path(log_dir)

    def _save_and_classify(self, rgb_img, save_name: str) -> dict[str, Any]:
        out_path = (self.capture_dir / _safe_capture_name(save_name)).resolve()
        rgb_img.save(out_path, format="PNG")
        bgr = pil_to_bgr(rgb_img)
        obs = classify_screen(bgr, self.ocr)
        payload: dict[str, Any] = {
            "state": obs.state.value,
            "area": obs.area,
            "progress": obs.progress,
            "ore": obs.ore,
            "header_text": obs.header_text,
            "size": [rgb_img.width, rgb_img.height],
            "image_path": str(out_path),
        }
        if obs.state == ScreenState.TUNE_UP:
            logger = AssistLogger(self.log_dir)
            try:
                dry_input = DryRunInputController(
                    logger,
                    cooldown_sec=self.cfg.window.click_cooldown_sec,
                    canonical_size=self.cfg.window.canonical_size,
                )
                spender = TuneUpSpender(self.cfg.tune_up, self.ocr, dry_input, logger)
                payload["tune_up"] = {
                    "active_tab": _detect_active_tab(bgr),
                    "multiplier": spender.read_multiplier(bgr),
                    "daily_limit": spender.read_daily_limit(bgr),
                    "cards": [
                        {
                            "title": card.title,
                            "level": card.level_text,
                            "button_state": card.button_state,
                            "cost": card.cost,
                            "button_xy": list(card.button_xy),
                        }
                        for card in spender.inspect_cards(bgr)
                    ],
                }
            finally:
                logger.close()
        return payload

    def wake_and_capture(self, save_name: str = "latest.png") -> dict[str, Any]:
        """Wake the game window if minimized, send it back, capture, and classify."""
        rgb_img = self.window_ctrl.wake_and_send_back()
        return self._save_and_classify(rgb_img, save_name)

    def capture_and_inspect(self, save_name: str = "latest.png") -> dict[str, Any]:
        """Capture the current background frame without waking and classify it."""
        info = self.window_ctrl.find_window()
        if info is None:
            raise RuntimeError("Target game window not found")
        rgb_img = self.window_ctrl.capture_rgb(info.hwnd)
        if rgb_img is None:
            raise RuntimeError("PrintWindow capture returned None")
        return self._save_and_classify(rgb_img, save_name)

    def click_canonical(
        self,
        x: int,
        y: int,
        *,
        capture_after: bool = True,
        delay_sec: float = 0.8,
        save_name: str = "after_click.png",
    ) -> dict[str, Any]:
        """Send an `fg_flash` click at canonical `(x, y)` and optionally capture after."""
        info = self.window_ctrl.find_window()
        if info is None:
            raise RuntimeError("Target game window not found")
        self.input_ctrl.click_client(info.hwnd, (int(x), int(y)), info.client_size)
        result: dict[str, Any] = {
            "clicked": [int(x), int(y)],
            "client_size": list(info.client_size),
        }
        if capture_after:
            if delay_sec > 0:
                time.sleep(delay_sec)
            result["after"] = self.capture_and_inspect(save_name=save_name)
        return result

    def ocr_box(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        *,
        enhance: bool = True,
    ) -> dict[str, Any]:
        """Capture the current frame and run RapidOCR on a canonical `(x1, y1, x2, y2)` box."""
        info = self.window_ctrl.find_window()
        if info is None:
            raise RuntimeError("Target game window not found")
        rgb_img = self.window_ctrl.capture_rgb(info.hwnd)
        if rgb_img is None:
            raise RuntimeError("PrintWindow capture returned None")
        bgr = pil_to_bgr(rgb_img)
        crop = crop_canonical(bgr, Box(int(x1), int(y1), int(x2), int(y2)))
        text = self.ocr.read_text(crop, enhance=enhance)
        return {"box": [int(x1), int(y1), int(x2), int(y2)], "text": text}

    def step_maze_once(
        self,
        *,
        dry_run: bool = False,
        save_name: str = "after_step.png",
    ) -> dict[str, Any]:
        """Execute a single `MazeRunner.step_once()` cycle and capture the resulting state."""
        logger = AssistLogger(self.log_dir)
        try:
            run_cfg = (
                replace(self.cfg, window=replace(self.cfg.window, dry_run=True))
                if dry_run
                else self.cfg
            )
            input_ctrl: InputController = (
                DryRunInputController(
                    logger,
                    cooldown_sec=run_cfg.window.click_cooldown_sec,
                    canonical_size=run_cfg.window.canonical_size,
                )
                if dry_run
                else self.input_ctrl
            )
            runner = MazeRunner(
                run_cfg,
                self.window_ctrl,
                input_ctrl,
                self.ocr,
                logger,
                hotkey_checker=lambda _vk: False,
            )
            action = runner.step_once()
            out: dict[str, Any] = {
                "action": action,
                "state": runner.last_state.value if runner.last_state is not None else None,
                "area": runner.current_area,
                "progress": runner.current_progress,
                "ore": runner.current_ore,
                "completed_runs": runner.completed_runs,
            }
            try:
                out["capture"] = self.capture_and_inspect(save_name=save_name)
            except RuntimeError:
                pass
            return out
        finally:
            logger.close()


def create_mcp_server(bridge: MuvLuvDesktopBridge) -> MCPServer:
    """Create and register the `muvluv-desktop` MCPServer tools around `bridge`."""
    server = MCPServer(
        name="muvluv-desktop",
        title="Muv-Luv Desktop Bridge",
        description=(
            "Background PrintWindow capture, fg_flash input, OCR, and single-step "
            "Maze Dive runner running on the user's interactive Windows desktop."
        ),
    )

    @server.tool()
    def wake_and_capture(save_name: str = "latest.png") -> dict[str, Any]:
        """Wake the game window, send it back, save PNG, and classify the current screen."""
        return bridge.wake_and_capture(save_name=save_name)

    @server.tool()
    def capture_and_inspect(save_name: str = "latest.png") -> dict[str, Any]:
        """Capture the game window in the background, save PNG, and classify the screen."""
        return bridge.capture_and_inspect(save_name=save_name)

    @server.tool()
    def click_canonical(
        x: int,
        y: int,
        capture_after: bool = True,
        delay_sec: float = 0.8,
        save_name: str = "after_click.png",
    ) -> dict[str, Any]:
        """Click canonical 1920x1013 coordinates `(x, y)` via fg_flash and inspect after."""
        return bridge.click_canonical(
            x,
            y,
            capture_after=capture_after,
            delay_sec=delay_sec,
            save_name=save_name,
        )

    @server.tool()
    def ocr_box(
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        enhance: bool = True,
    ) -> dict[str, Any]:
        """Run RapidOCR on a canonical `(x1, y1, x2, y2)` region of the current game screen."""
        return bridge.ocr_box(x1, y1, x2, y2, enhance=enhance)

    @server.tool()
    def step_maze_once(
        dry_run: bool = False,
        save_name: str = "after_step.png",
    ) -> dict[str, Any]:
        """Run one MazeRunner.step_once() cycle and return the action + new screen state."""
        return bridge.step_maze_once(dry_run=dry_run, save_name=save_name)

    return server


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for `muvluv-assist-mcp` Streamable HTTP server."""
    parser = argparse.ArgumentParser(
        prog="muvluv-assist-mcp",
        description="Run the Muv-Luv Desktop MCP server (Streamable HTTP).",
    )
    parser.add_argument("--config", type=Path, default=None, help="Path to config.yaml")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument(
        "--capture-dir",
        type=Path,
        default=None,
        help="Directory for captured PNGs (default: logs/mcp_captures)",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=None,
        help="Directory for logs (default: logs)",
    )
    args = parser.parse_args(argv)

    default_cfg = default_config_path()
    cfg = (
        load_config(args.config)
        if args.config is not None
        else (load_config(default_cfg) if default_cfg.is_file() else AppConfig())
    )
    log_dir = args.log_dir if args.log_dir is not None else default_log_dir()
    capture_dir = args.capture_dir if args.capture_dir is not None else (log_dir / "mcp_captures")
    bridge = MuvLuvDesktopBridge(
        cfg,
        capture_dir=capture_dir,
        log_dir=log_dir,
    )
    server = create_mcp_server(bridge)
    print(f"Starting muvluv-desktop MCP server at http://{args.host}:{args.port}/mcp")
    uvicorn.run(server.streamable_http_app(), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
