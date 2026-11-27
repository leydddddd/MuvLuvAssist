import ctypes
import struct
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

from muvluv_assist.config import WindowConfig
from muvluv_assist.win32.window import (
    PROCESSENTRY32W,
    CtypesWin32Api,
    GameWindowController,
    WindowInfo,
)


def test_wake_restores_iconic_window_verifies_nonblack_and_returns_behind(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _sec: None)
    calls = []
    frames = iter(
        [
            Image.new("RGB", (64, 64), (0, 0, 0)),        # initial black frame
            Image.new("RGB", (64, 64), (120, 140, 160)),  # awake non-black frame
        ]
    )

    class FakeApi:
        def find_target(self, proc, title):
            return WindowInfo(
                hwnd=101,
                pid=3960,
                title=title,
                iconic=True,
                foreground=False,
                client_size=(1920, 1013),
            )

        def get_foreground(self):
            return 202

        def show_window(self, hwnd, cmd):
            calls.append(("show", hwnd, cmd))

        def set_foreground(self, hwnd):
            calls.append(("fg", hwnd))

        def set_window_bottom(self, hwnd):
            calls.append(("bottom", hwnd))

        def capture_printwindow(self, hwnd):
            return next(frames)

    ctrl = GameWindowController(WindowConfig(), api=FakeApi())
    img = ctrl.wake_and_send_back(max_attempts=3)
    assert img.size == (64, 64)
    assert ("show", 101, 4) in calls  # SW_SHOWNOACTIVATE or SW_RESTORE
    assert ("fg", 202) in calls       # restored previous foreground window
    assert ("bottom", 101) in calls   # sent game back behind active windows


def test_wake_raises_and_restores_foreground_when_frames_stay_black(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _sec: None)
    calls = []

    class AlwaysBlackApi:
        def find_target(self, proc, title):
            return WindowInfo(
                hwnd=101,
                pid=3960,
                title=title,
                iconic=False,
                foreground=False,
                client_size=(1920, 1013),
            )

        def get_foreground(self):
            return 202

        def show_window(self, hwnd, cmd):
            calls.append(("show", hwnd, cmd))

        def set_foreground(self, hwnd):
            calls.append(("fg", hwnd))

        def set_window_bottom(self, hwnd):
            calls.append(("bottom", hwnd))

        def capture_printwindow(self, hwnd):
            return Image.new("RGB", (64, 64), (0, 0, 0))

    ctrl = GameWindowController(WindowConfig(), api=AlwaysBlackApi())
    with pytest.raises(RuntimeError, match="non-black"):
        ctrl.wake_and_send_back(max_attempts=2)
    assert ("fg", 202) in calls
    assert ("bottom", 101) in calls


def test_wake_fast_path_when_already_non_black_sends_window_bottom():
    calls = []

    class AwakeApi:
        def find_target(self, proc, title):
            return WindowInfo(
                hwnd=101,
                pid=3960,
                title=title,
                iconic=False,
                foreground=False,
                client_size=(1920, 1013),
            )

        def get_foreground(self):
            return 202

        def show_window(self, hwnd, cmd):
            calls.append(("show", hwnd, cmd))

        def set_foreground(self, hwnd):
            calls.append(("fg", hwnd))

        def set_window_bottom(self, hwnd):
            calls.append(("bottom", hwnd))

        def capture_printwindow(self, hwnd):
            return Image.new("RGB", (64, 64), (80, 90, 100))

    ctrl = GameWindowController(WindowConfig(), api=AwakeApi())
    img = ctrl.wake_and_send_back(max_attempts=3)
    assert img.size == (64, 64)
    assert ("bottom", 101) in calls
    assert not any(c[0] in ("show", "fg") for c in calls)


def test_wake_raises_when_target_window_not_found():
    class MissingApi:
        def find_target(self, proc, title):
            return None

        def get_foreground(self):
            return 202

        def show_window(self, hwnd, cmd):
            pass

        def set_foreground(self, hwnd):
            pass

        def set_window_bottom(self, hwnd):
            pass

        def capture_printwindow(self, hwnd):
            return None

    ctrl = GameWindowController(WindowConfig(), api=MissingApi())
    with pytest.raises(RuntimeError, match="not found"):
        ctrl.wake_and_send_back()


def test_find_window_and_capture_rgb_converts_non_rgb_mode():
    seen = []

    class RgbaApi:
        def find_target(self, proc, title):
            seen.append((proc, title))
            return WindowInfo(
                hwnd=55,
                pid=999,
                title=title,
                iconic=False,
                foreground=False,
                client_size=(1280, 675),
            )

        def get_foreground(self):
            return 202

        def show_window(self, hwnd, cmd):
            pass

        def set_foreground(self, hwnd):
            pass

        def set_window_bottom(self, hwnd):
            pass

        def capture_printwindow(self, hwnd):
            return Image.new("RGBA", (32, 32), (10, 20, 30, 255))

    cfg = WindowConfig()
    ctrl = GameWindowController(cfg, api=RgbaApi())
    info = ctrl.find_window()
    assert info is not None
    assert info.hwnd == 55
    assert seen == [(cfg.process_name, cfg.window_title)]

    rgb = ctrl.capture_rgb(55)
    assert rgb is not None
    assert rgb.mode == "RGB"
    assert rgb.getpixel((0, 0)) == (10, 20, 30)


def test_ctypes_capture_printwindow_cleans_up_gdi_handles_on_failure():
    gdi_ops = []

    class FakeUser32:
        def SetProcessDPIAware(self):
            return 1

        def IsWindow(self, hwnd):
            return 1

        def IsIconic(self, hwnd):
            return 0

        def GetClientRect(self, hwnd, rect_ptr):
            rect = rect_ptr._obj
            rect.left = 0
            rect.top = 0
            rect.right = 100
            rect.bottom = 50
            return 1

        def GetDC(self, hwnd):
            gdi_ops.append(("GetDC", hwnd.value))
            return 1001

        def ReleaseDC(self, hwnd, hdc):
            gdi_ops.append(("ReleaseDC", hwnd.value, hdc))
            return 1

        def PrintWindow(self, hwnd, hdc, flags):
            gdi_ops.append(("PrintWindow", hwnd.value, hdc, flags))
            return 0  # simulate PrintWindow failure

    class FakeGdi32:
        def CreateCompatibleDC(self, hdc):
            gdi_ops.append(("CreateCompatibleDC", hdc))
            return 2002

        def CreateCompatibleBitmap(self, hdc, w, h):
            gdi_ops.append(("CreateCompatibleBitmap", hdc, w, h))
            return 3003

        def SelectObject(self, hdc, obj):
            gdi_ops.append(("SelectObject", hdc, obj))
            return 4004

        def DeleteObject(self, obj):
            gdi_ops.append(("DeleteObject", obj))
            return 1

        def DeleteDC(self, hdc):
            gdi_ops.append(("DeleteDC", hdc))
            return 1

        def GetDIBits(self, *args):
            raise AssertionError("GetDIBits should not run when PrintWindow fails")

    api = CtypesWin32Api(user32=FakeUser32(), gdi32=FakeGdi32(), kernel32=SimpleNamespace())
    result = api.capture_printwindow(101)
    assert result is None
    assert ("PrintWindow", 101, 2002, 3) in gdi_ops
    assert ("SelectObject", 2002, 4004) in gdi_ops
    assert ("DeleteObject", 3003) in gdi_ops
    assert ("DeleteDC", 2002) in gdi_ops
    assert ("ReleaseDC", 101, 1001) in gdi_ops


def test_ctypes_process_entry_64bit_size_and_dpi_aware_called():
    if struct.calcsize("P") == 8:
        assert ctypes.sizeof(PROCESSENTRY32W) == 568

    dpi_calls = []

    class FakeUser32:
        def SetProcessDPIAware(self):
            dpi_calls.append(True)
            return 1

    CtypesWin32Api(user32=FakeUser32(), gdi32=SimpleNamespace(), kernel32=SimpleNamespace())
    assert dpi_calls == [True]


def test_ctypes_capture_printwindow_success_converts_bgrx_and_cleans_up_gdi_handles():
    gdi_ops = []

    class FakeUser32:
        def SetProcessDPIAware(self):
            return 1

        def IsWindow(self, hwnd):
            return 1

        def IsIconic(self, hwnd):
            return 0

        def GetClientRect(self, hwnd, rect_ptr):
            rect = rect_ptr._obj
            rect.left = 0
            rect.top = 0
            rect.right = 2
            rect.bottom = 1
            return 1

        def GetDC(self, hwnd):
            gdi_ops.append(("GetDC", hwnd.value))
            return 1001

        def ReleaseDC(self, hwnd, hdc):
            gdi_ops.append(("ReleaseDC", hwnd.value, hdc))
            return 1

        def PrintWindow(self, hwnd, hdc, flags):
            gdi_ops.append(("PrintWindow", hwnd.value, hdc, flags))
            return 1

    class FakeGdi32:
        def CreateCompatibleDC(self, hdc):
            gdi_ops.append(("CreateCompatibleDC", hdc))
            return 2002

        def CreateCompatibleBitmap(self, hdc, w, h):
            gdi_ops.append(("CreateCompatibleBitmap", hdc, w, h))
            return 3003

        def SelectObject(self, hdc, obj):
            gdi_ops.append(("SelectObject", hdc, obj))
            return 4004

        def GetDIBits(self, hdc, bmp, start, lines, buf, bmi_ptr, usage):
            gdi_ops.append(("GetDIBits", hdc, bmp, start, lines, usage))
            # BGRX for two pixels: (R=30, G=20, B=10), (R=60, G=50, B=40)
            raw = bytes([10, 20, 30, 255, 40, 50, 60, 0])
            ctypes.memmove(buf, raw, len(raw))
            return lines

        def DeleteObject(self, obj):
            gdi_ops.append(("DeleteObject", obj))
            return 1

        def DeleteDC(self, hdc):
            gdi_ops.append(("DeleteDC", hdc))
            return 1

    api = CtypesWin32Api(user32=FakeUser32(), gdi32=FakeGdi32(), kernel32=SimpleNamespace())
    img = api.capture_printwindow(101)
    assert img is not None
    assert img.mode == "RGB"
    assert img.size == (2, 1)
    assert img.getpixel((0, 0)) == (30, 20, 10)
    assert img.getpixel((1, 0)) == (60, 50, 40)
    assert ("SelectObject", 2002, 4004) in gdi_ops
    assert ("DeleteObject", 3003) in gdi_ops
    assert ("DeleteDC", 2002) in gdi_ops
    assert ("ReleaseDC", 101, 1001) in gdi_ops


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 DLL smoke test requires Windows")
def test_ctypes_real_win32_dll_prototypes_and_missing_process_lookup():
    api = CtypesWin32Api()
    assert api.find_target("nonexistent_muvluv_process_xyz.exe", "NoSuchTitle") is None
    assert api.capture_printwindow(0) is None
