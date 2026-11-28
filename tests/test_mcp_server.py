"""Tests for the Streamable HTTP desktop MCP bridge and server registration."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from muvluv_assist.config import AppConfig, WindowConfig
from muvluv_assist.mcp_server import MuvLuvDesktopBridge, create_mcp_server
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.win32.window import WindowInfo


def _make_fake_lobby() -> Image.Image:
    img = Image.new("RGB", (1920, 1013), (20, 30, 52))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 260, 72), fill=(25, 35, 60))
    draw.text((20, 18), "Maze Dive", fill=(255, 255, 255))
    draw.text((1520, 445), "020", fill=(255, 255, 255))
    return img


class _FakeWindowCtrl:
    def __init__(self, frame: Image.Image) -> None:
        self.frame = frame
        self.woke = False

    def find_window(self) -> WindowInfo:
        return WindowInfo(
            hwnd=123,
            pid=999,
            title="MUV-LUV GIRLS GARDEN X",
            iconic=False,
            foreground=False,
            client_size=(1920, 1013),
        )

    def wake_and_send_back(self) -> Image.Image:
        self.woke = True
        return self.frame

    def capture_rgb(self, hwnd: int) -> Image.Image:
        return self.frame


class _FakeInputCtrl:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int]] = []

    def click_client(
        self, hwnd: int, xy: tuple[int, int], client_size: tuple[int, int]
    ) -> bool:
        self.clicks.append(xy)
        return True


def test_desktop_bridge_tools_and_mcp_server_app(tmp_path: Path):
    frame = _make_fake_lobby()
    win_ctrl = _FakeWindowCtrl(frame)
    input_ctrl = _FakeInputCtrl()
    bridge = MuvLuvDesktopBridge(
        AppConfig(window=WindowConfig(screenshot_interval_sec=0.0)),
        window_ctrl=win_ctrl,
        input_ctrl=input_ctrl,
        ocr=OcrEngine(),
        capture_dir=tmp_path / "mcp_captures",
        log_dir=tmp_path / "logs",
    )

    woke = bridge.wake_and_capture("wake.png")
    assert win_ctrl.woke is True
    assert Path(woke["image_path"]).is_file()
    assert woke["size"] == [1920, 1013]

    inspected = bridge.capture_and_inspect("inspect.png")
    assert Path(inspected["image_path"]).is_file()

    clicked = bridge.click_canonical(1720, 830, capture_after=True, delay_sec=0.0)
    assert clicked["clicked"] == [1720, 830]
    assert input_ctrl.clicks == [(1720, 830)]
    assert "after" in clicked

    ocr_res = bridge.ocr_box(0, 0, 260, 72)
    assert ocr_res["box"] == [0, 0, 260, 72]
    assert isinstance(ocr_res["text"], str)

    step_res = bridge.step_maze_once(dry_run=True)
    assert "action" in step_res
    assert "state" in step_res

    server = create_mcp_server(bridge)
    app = server.streamable_http_app()
    assert app is not None
