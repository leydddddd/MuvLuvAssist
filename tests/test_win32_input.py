import ctypes
import struct
from types import SimpleNamespace

import pytest

from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.win32.input import (
    INPUT,
    DryRunInputController,
    FgFlashInputController,
    scale_client_point,
)
from muvluv_assist.win32.window import CtypesWin32Api


def test_fg_flash_restores_foreground_and_cursor_even_when_sendinput_fails():
    calls = []

    class ErrApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return (50, 60)

        def client_to_screen(self, hwnd, xy):
            return (xy[0] + 10, xy[1] + 20)

        def attach_set_foreground(self, hwnd):
            calls.append(("fg", hwnd))

        def restore_foreground(self, hwnd):
            calls.append(("restore_fg", hwnd))

        def set_cursor_pos(self, xy):
            calls.append(("cursor", xy))

        def send_left_click(self, down_ms):
            raise OSError("SendInput blocked")

    ctrl = FgFlashInputController(cooldown_sec=0.0, mouse_down_ms=30, api=ErrApi())
    with pytest.raises(OSError):
        ctrl.click_client(101, (960, 506), (1920, 1013))
    assert ("cursor", (50, 60)) in calls
    assert ("restore_fg", 202) in calls


def test_fg_flash_scales_canonical_coordinates_and_enforces_cooldown(monkeypatch):
    sent = []

    class OkApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return (1, 2)

        def client_to_screen(self, hwnd, xy):
            sent.append(xy)
            return xy

        def attach_set_foreground(self, hwnd):
            pass

        def restore_foreground(self, hwnd):
            pass

        def set_cursor_pos(self, xy):
            pass

        def send_left_click(self, down_ms):
            pass

    t = [100.0]
    monkeypatch.setattr("time.monotonic", lambda: t[0])
    ctrl = FgFlashInputController(cooldown_sec=0.6, mouse_down_ms=30, api=OkApi())
    assert ctrl.click_client(101, (960, 506), (1280, 675)) is True
    assert sent[0] == (640, 337)
    assert ctrl.click_client(101, (960, 506), (1280, 675)) is False
    t[0] = 100.7
    assert ctrl.click_client(101, (960, 506), (1280, 675)) is True


def test_fg_flash_restores_foreground_even_if_cursor_restore_fails():
    calls = []

    class CursorFailApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return (50, 60)

        def client_to_screen(self, hwnd, xy):
            return xy

        def attach_set_foreground(self, hwnd):
            pass

        def restore_foreground(self, hwnd):
            calls.append(("restore_fg", hwnd))

        def set_cursor_pos(self, xy):
            calls.append(("cursor", xy))
            if xy == (50, 60):
                raise OSError("SetCursorPos failed")

        def send_left_click(self, down_ms):
            calls.append(("click", down_ms))

    ctrl = FgFlashInputController(cooldown_sec=0.0, mouse_down_ms=25, api=CursorFailApi())
    with pytest.raises(OSError, match="SetCursorPos failed"):
        ctrl.click_client(101, (960, 506), (1920, 1013))
    assert ("restore_fg", 202) in calls


def test_fg_flash_settle_delays_and_restore_order(monkeypatch):
    events = []

    class TraceApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return (50, 60)

        def client_to_screen(self, hwnd, xy):
            return (xy[0] + 10, xy[1] + 20)

        def attach_set_foreground(self, hwnd):
            events.append(("attach_fg", hwnd))

        def restore_foreground(self, hwnd):
            events.append(("restore_fg", hwnd))

        def set_cursor_pos(self, xy):
            events.append(("cursor", xy))

        def send_left_click(self, down_ms):
            events.append(("click", down_ms))

    monkeypatch.setattr("time.sleep", lambda sec: events.append(("sleep", round(sec * 1000))))
    ctrl = FgFlashInputController(cooldown_sec=0.0, mouse_down_ms=30, api=TraceApi())
    assert ctrl.pre_click_settle_ms == 35
    assert ctrl.post_click_settle_ms == 35
    assert ctrl.click_client(101, (960, 506), (1920, 1013)) is True
    assert events == [
        ("attach_fg", 101),
        ("cursor", (970, 526)),
        ("sleep", 35),
        ("click", 30),
        ("sleep", 35),
        ("restore_fg", 202),
        ("cursor", (50, 60)),
    ]


def test_fg_flash_skips_foreground_switch_when_already_foreground(monkeypatch):
    events = []

    class AlreadyFgApi:
        def get_foreground(self):
            return 101

        def get_cursor_pos(self):
            return (50, 60)

        def client_to_screen(self, hwnd, xy):
            return xy

        def attach_set_foreground(self, hwnd):
            events.append(("attach_fg", hwnd))

        def restore_foreground(self, hwnd):
            events.append(("restore_fg", hwnd))

        def set_cursor_pos(self, xy):
            events.append(("cursor", xy))

        def send_left_click(self, down_ms):
            events.append(("click", down_ms))

    monkeypatch.setattr("time.sleep", lambda _sec: None)
    ctrl = FgFlashInputController(
        cooldown_sec=0.0,
        mouse_down_ms=18,
        pre_click_settle_ms=15,
        post_click_settle_ms=15,
        api=AlreadyFgApi(),
    )
    assert ctrl.click_client(101, (960, 506), (1920, 1013)) is True
    assert events == [
        ("cursor", (960, 506)),
        ("click", 18),
        ("cursor", (50, 60)),
    ]


def test_fg_flash_zero_settle_skips_sleep_and_negative_settle_raises(monkeypatch):
    events = []

    class TraceApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return (50, 60)

        def client_to_screen(self, hwnd, xy):
            return xy

        def attach_set_foreground(self, hwnd):
            events.append(("attach_fg", hwnd))

        def restore_foreground(self, hwnd):
            events.append(("restore_fg", hwnd))

        def set_cursor_pos(self, xy):
            events.append(("cursor", xy))

        def send_left_click(self, down_ms):
            events.append(("click", down_ms))

    monkeypatch.setattr("time.sleep", lambda sec: events.append(("sleep", sec)))
    ctrl = FgFlashInputController(
        cooldown_sec=0.0,
        mouse_down_ms=30,
        api=TraceApi(),
        pre_click_settle_ms=0,
        post_click_settle_ms=0,
    )
    assert ctrl.click_client(101, (960, 506), (1920, 1013)) is True
    assert events == [
        ("attach_fg", 101),
        ("cursor", (960, 506)),
        ("click", 30),
        ("restore_fg", 202),
        ("cursor", (50, 60)),
    ]

    with pytest.raises(ValueError, match="pre_click_settle_ms"):
        FgFlashInputController(0.0, 30, api=TraceApi(), pre_click_settle_ms=-1)
    with pytest.raises(ValueError, match="post_click_settle_ms"):
        FgFlashInputController(0.0, 30, api=TraceApi(), post_click_settle_ms=-1)


def test_fg_flash_restores_cursor_even_if_restore_foreground_fails(monkeypatch):
    calls = []

    class FgRestoreFailApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return (50, 60)

        def client_to_screen(self, hwnd, xy):
            return xy

        def attach_set_foreground(self, hwnd):
            pass

        def restore_foreground(self, hwnd):
            calls.append(("restore_fg", hwnd))
            raise OSError("SetForegroundWindow failed")

        def set_cursor_pos(self, xy):
            calls.append(("cursor", xy))

        def send_left_click(self, down_ms):
            pass

    monkeypatch.setattr("time.sleep", lambda _sec: None)
    ctrl = FgFlashInputController(cooldown_sec=0.0, mouse_down_ms=25, api=FgRestoreFailApi())
    with pytest.raises(OSError, match="SetForegroundWindow failed"):
        ctrl.click_client(101, (960, 506), (1920, 1013))
    assert ("cursor", (50, 60)) in calls


def test_scale_client_point_clamps_bounds_and_rejects_invalid_client_size():
    assert scale_client_point((960, 506), (1280, 675)) == (640, 337)
    assert scale_client_point((-25, -10), (800, 422)) == (0, 0)
    assert scale_client_point((5000, 5000), (800, 422)) == (799, 421)
    with pytest.raises(ValueError, match="client_size"):
        scale_client_point((100, 100), (0, 675))


def test_dry_run_input_controller_logs_scaled_click(tmp_path):
    logger = AssistLogger(log_dir=tmp_path)
    try:
        ctrl = DryRunInputController(logger)
        assert ctrl.click_client(101, (960, 506), (1280, 675)) is True
    finally:
        logger.close()

    status_txt = (tmp_path / "status.log").read_text(encoding="utf-8")
    assert "DRY-RUN" in status_txt
    assert "(640, 337)" in status_txt


def test_ctypes_input_struct_size_and_left_up_sent_on_sleep_interrupt(monkeypatch):
    if struct.calcsize("P") == 8:
        assert ctypes.sizeof(INPUT) == 40

    sent_events = []

    class FakeUser32:
        def SetProcessDPIAware(self):
            return 1

        def SendInput(self, count, inputs_ptr, size):
            assert count == 1
            assert size == ctypes.sizeof(INPUT)
            inp = ctypes.cast(inputs_ptr, ctypes.POINTER(INPUT)).contents
            sent_events.append((inp.type, inp.union.mi.dwFlags))
            return 1

    def interrupted_sleep(_sec):
        raise KeyboardInterrupt()

    monkeypatch.setattr("time.sleep", interrupted_sleep)
    api = CtypesWin32Api(user32=FakeUser32(), gdi32=SimpleNamespace(), kernel32=SimpleNamespace())
    with pytest.raises(KeyboardInterrupt):
        api.send_left_click(35)

    # MOUSEEVENTF_LEFTDOWN = 0x0002, MOUSEEVENTF_LEFTUP = 0x0004
    assert sent_events == [(0, 0x0002), (0, 0x0004)]


def test_direct_bridge_input_controller_posts_scaled_click_and_handles_errors(monkeypatch):
    import json
    import urllib.error
    from muvluv_assist.win32.input import DirectBridgeInputController

    posted = []

    class FakeResp:
        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=0):
        posted.append((req.full_url, json.loads(req.data.decode("utf-8")), timeout))
        return FakeResp(b'{"clicked": true, "target": "Btn_Prepare"}')

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    ctrl = DirectBridgeInputController(cooldown_sec=0.0, mouse_down_ms=20, timeout_sec=1.5)
    assert ctrl.click_client(101, (960, 506), (1280, 675)) is True
    assert len(posted) == 1
    assert posted[0][0] == "http://127.0.0.1:8766/click"
    assert posted[0][1] == {"x": 640, "y": 337, "hold_ms": 20}

    def fail_urlopen(req, timeout=0):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", fail_urlopen)
    with pytest.raises(RuntimeError, match="Direct Bridge unreachable"):
        ctrl.click_client(101, (960, 506), (1280, 675))


def test_stealth_follow_aborts_on_cursor_drift_and_cleans_up(monkeypatch):
    from muvluv_assist.win32.input import StealthFollowInputController

    calls = []
    cursors = [(500, 500), (510, 500)]

    class DriftApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return cursors.pop(0) if cursors else (510, 500)

        def get_window_rect(self, hwnd):
            return (0, 0, 1920, 1013)

        def client_to_screen(self, hwnd, xy):
            if xy == (0, 0):
                return (0, 0)
            return (500, 500)

        def move_window(self, hwnd, x, y):
            calls.append(("move", x, y))

        def cloak_window(self, hwnd):
            calls.append(("cloak", hwnd))
            return 0

        def uncloak_window(self, hwnd, prev):
            calls.append(("uncloak", hwnd))

        def attach_set_foreground(self, hwnd):
            calls.append(("fg", hwnd))

        def restore_foreground(self, hwnd):
            calls.append(("restore_fg", hwnd))

        def get_root_window_at_point(self, x, y):
            return 101

        def send_left_click(self, down_ms):
            calls.append(("click", down_ms))

    monkeypatch.setattr("time.sleep", lambda _s: None)
    ctrl = StealthFollowInputController(cooldown_sec=0.0, mouse_down_ms=18, api=DriftApi())
    assert ctrl.click_client(101, (960, 506), (1920, 1013)) is False
    assert ("click", 18) not in calls
    assert ("restore_fg", 202) in calls
    assert ("move", 0, 0) in calls
    assert ("uncloak", 101) in calls


def test_stealth_follow_falls_back_when_clamped_or_occluded(monkeypatch):
    from muvluv_assist.win32.input import StealthFollowInputController

    calls = []

    class ClampedApi:
        def get_foreground(self):
            return 202

        def get_cursor_pos(self):
            return (500, 500)

        def set_cursor_pos(self, xy):
            calls.append(("set_cursor", xy))

        def get_window_rect(self, hwnd):
            return (0, 0, 1920, 1013)

        def client_to_screen(self, hwnd, xy):
            if xy == (0, 0):
                return (0, 0)
            return (400, 500)  # 100px off -> clamped

        def move_window(self, hwnd, x, y):
            calls.append(("move", x, y))

        def cloak_window(self, hwnd):
            calls.append(("cloak", hwnd))
            return 0

        def uncloak_window(self, hwnd, prev):
            calls.append(("uncloak", hwnd))

        def attach_set_foreground(self, hwnd):
            calls.append(("fg", hwnd))

        def restore_foreground(self, hwnd):
            calls.append(("restore_fg", hwnd))

        def send_left_click(self, down_ms):
            calls.append(("click", down_ms))

    monkeypatch.setattr("time.sleep", lambda _s: None)
    ctrl = StealthFollowInputController(cooldown_sec=0.0, mouse_down_ms=18, api=ClampedApi())
    assert ctrl.click_client(101, (960, 506), (1920, 1013)) is True
    assert ("move", 0, 0) in calls
    assert ("uncloak", 101) in calls
    assert ("click", 18) in calls


def test_direct_bridge_battle_config_clamps_and_toggles_debug(monkeypatch):
    import json
    from muvluv_assist.win32.input import DirectBridgeInputController

    calls = []

    class FakeResp:
        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=0):
        calls.append((req.full_url, json.loads(req.data.decode("utf-8"))))
        return FakeResp(b'{"ok": true, "noa_debugger_visible": true}')

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    ctrl = DirectBridgeInputController(cooldown_sec=0.0)
    ctrl.apply_battle_config(True, 4.0)
    ctrl.apply_battle_config(True, 15.0)
    ctrl.apply_battle_config(False, 0.5)
    ctrl.toggle_noa_debugger()

    assert calls[0] == ("http://127.0.0.1:8766/battle/config", {"bypass_skip_lock": True, "menu_time_scale": 4.0})
    assert calls[1] == ("http://127.0.0.1:8766/battle/config", {"bypass_skip_lock": True, "menu_time_scale": 10.0})
    assert calls[2] == ("http://127.0.0.1:8766/battle/config", {"bypass_skip_lock": False, "menu_time_scale": 1.0})
    assert calls[3] == ("http://127.0.0.1:8766/debug/toggle", {})


def test_direct_bridge_get_state_and_roster_with_fallback(monkeypatch):
    import urllib.error
    from muvluv_assist.win32.input import DirectBridgeInputController

    class FakeResp:
        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def ok_urlopen(req, timeout=0):
        if req.full_url.endswith("/state"):
            return FakeResp(b'{"ok": true, "maze": {"area": 50, "ore": 124}}')
        return FakeResp(b'{"ok": true, "characters": [{"character_id": 1, "level": 80, "rarity": 7}]}')

    monkeypatch.setattr("urllib.request.urlopen", ok_urlopen)
    ctrl = DirectBridgeInputController(cooldown_sec=0.0)
    st = ctrl.get_state()
    assert st is not None and st["maze"]["area"] == 50
    ros = ctrl.get_roster()
    assert ros == [{"character_id": 1, "level": 80, "rarity": 7}]
    info = ctrl.get_roster_info()
    assert info is not None and info["ok"] is True

    def fail_urlopen(req, timeout=0):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("urllib.request.urlopen", fail_urlopen)
    assert ctrl.get_state() is None
    assert ctrl.get_roster() is None

    # Occluded by another root HWND -> also falls back cleanly
    calls.clear()

    class OccludedApi(ClampedApi):
        def client_to_screen(self, hwnd, xy):
            return (0, 0) if xy == (0, 0) else (500, 500)

        def get_root_window_at_point(self, x, y):
            return 999  # different HWND

    ctrl2 = StealthFollowInputController(cooldown_sec=0.0, mouse_down_ms=18, api=OccludedApi())
    assert ctrl2.click_client(101, (960, 506), (1920, 1013)) is True
    assert ("move", 0, 0) in calls
    assert ("uncloak", 101) in calls
    assert ("click", 18) in calls


def test_direct_bridge_battle_config_clamps_and_toggles_debug(monkeypatch):
    import json
    from muvluv_assist.win32.input import DirectBridgeInputController

    calls = []

    class FakeResp:
        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=0):
        calls.append((req.full_url, json.loads(req.data.decode("utf-8"))))
        return FakeResp(b'{"ok": true, "noa_debugger_visible": true}')

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    ctrl = DirectBridgeInputController(cooldown_sec=0.0)
    ctrl.apply_battle_config(True, 4.0)
    ctrl.apply_battle_config(True, 15.0)
    ctrl.apply_battle_config(False, 0.5)
    ctrl.toggle_noa_debugger()

    assert calls[0] == ("http://127.0.0.1:8766/battle/config", {"bypass_skip_lock": True, "menu_time_scale": 4.0})
    assert calls[1] == ("http://127.0.0.1:8766/battle/config", {"bypass_skip_lock": True, "menu_time_scale": 10.0})
    assert calls[2] == ("http://127.0.0.1:8766/battle/config", {"bypass_skip_lock": False, "menu_time_scale": 1.0})
    assert calls[3] == ("http://127.0.0.1:8766/debug/toggle", {})


def test_direct_bridge_get_state_and_roster_with_fallback(monkeypatch):
    import urllib.error
    from muvluv_assist.win32.input import DirectBridgeInputController

    class FakeResp:
        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def ok_urlopen(req, timeout=0):
        if req.full_url.endswith("/state"):
            return FakeResp(b'{"ok": true, "maze": {"area": 50, "ore": 124}}')
        return FakeResp(b'{"ok": true, "characters": [{"character_id": 1, "level": 80, "rarity": 7}]}')

    monkeypatch.setattr("urllib.request.urlopen", ok_urlopen)
    ctrl = DirectBridgeInputController(cooldown_sec=0.0)
    st = ctrl.get_state()
    assert st is not None and st["maze"]["area"] == 50
    ros = ctrl.get_roster()
    assert ros == [{"character_id": 1, "level": 80, "rarity": 7}]
    info = ctrl.get_roster_info()
    assert info is not None and info["ok"] is True

    def fail_urlopen(req, timeout=0):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("urllib.request.urlopen", fail_urlopen)
    assert ctrl.get_state() is None
    assert ctrl.get_roster() is None


def test_direct_bridge_click_button_posts_path_and_fallback_coords(monkeypatch):
    import json
    import urllib.error
    from muvluv_assist.win32.input import DirectBridgeInputController

    posted = []

    class FakeResp:
        def __init__(self, payload: bytes):
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=0):
        posted.append((req.full_url, json.loads(req.data.decode("utf-8")), timeout))
        return FakeResp(b'{"clicked": true, "target": "PreparationButton"}')

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    t = [100.0]
    monkeypatch.setattr("time.monotonic", lambda: t[0])
    ctrl = DirectBridgeInputController(cooldown_sec=0.5, mouse_down_ms=20, timeout_sec=1.5)
    assert (
        ctrl.click_button(
            "MazeLobby/PreparationButton",
            fallback_canonical_xy=(960, 506),
            client_size=(1280, 675),
        )
        is True
    )
    assert len(posted) == 1
    assert posted[0][0] == "http://127.0.0.1:8766/click_button"
    assert posted[0][1] == {
        "path": "MazeLobby/PreparationButton",
        "x": 640,
        "y": 337,
    }
    # Cooldown suppresses immediate repeat
    assert (
        ctrl.click_button(
            "MazeLobby/PreparationButton",
            fallback_canonical_xy=(960, 506),
            client_size=(1280, 675),
        )
        is False
    )
    t[0] = 101.0

    def fail_urlopen(req, timeout=0):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", fail_urlopen)
    with pytest.raises(RuntimeError, match="Direct Bridge unreachable"):
        ctrl.click_button("MazeLobby/PreparationButton")


def test_direct_bridge_click_button_optional_text_payload(monkeypatch):
    import json
    from muvluv_assist.win32.input import DirectBridgeInputController

    posted = []

    class FakeResp:
        def read(self) -> bytes:
            return b'{"clicked": true, "target": "Cell(Clone)"}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=0):
        posted.append(json.loads(req.data.decode("utf-8")))
        return FakeResp()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    t = [100.0]
    monkeypatch.setattr("time.monotonic", lambda: t[0])
    ctrl = DirectBridgeInputController(cooldown_sec=0.5, mouse_down_ms=20, timeout_sec=1.5)

    assert ctrl.click_button("Path/Cell(Clone)", text="29") is True
    assert posted[0] == {"path": "Path/Cell(Clone)", "text": "29"}

    t[0] = 101.0
    assert ctrl.click_button("Path/Cell(Clone)") is True
    assert posted[1] == {"path": "Path/Cell(Clone)"}

    t[0] = 102.0
    assert ctrl.click_button("Path/Cell(Clone)", text="   ") is True
    assert posted[2] == {"path": "Path/Cell(Clone)"}


def test_ctypes_find_target_falls_back_to_process_and_unity_class_when_title_mismatches(monkeypatch):
    windows = [
        (101, 4242, True, "HelperOverlay", "Static", (400, 300)),
        (202, 4242, True, "マブラヴ ガールズガーデンX", "UnityWndClass", (1920, 1080)),
    ]
    win_by_hwnd = {w[0]: w for w in windows}

    class FakeUser32:
        def SetProcessDPIAware(self):
            return 1

        def GetForegroundWindow(self):
            return 202

        def EnumWindows(self, cb, lparam):
            for hwnd, *_ in windows:
                if not cb(hwnd, lparam):
                    break
            return 1

        def IsWindowVisible(self, hwnd_w):
            w = win_by_hwnd.get(int(hwnd_w.value))
            return 1 if (w and w[2]) else 0

        def GetWindowThreadProcessId(self, hwnd_w, pid_ptr):
            w = win_by_hwnd.get(int(hwnd_w.value))
            if w and pid_ptr:
                pid_ptr._obj.value = w[1]
            return 1

        def GetWindowTextLengthW(self, hwnd_w):
            w = win_by_hwnd.get(int(hwnd_w.value))
            return len(w[3]) if w else 0

        def GetWindowTextW(self, hwnd_w, buf, _size):
            w = win_by_hwnd.get(int(hwnd_w.value))
            title = w[3] if w else ""
            buf.value = title
            return len(title)

        def GetClassNameW(self, hwnd_w, buf, _size):
            w = win_by_hwnd.get(int(hwnd_w.value))
            cls_name = w[4] if w else ""
            buf.value = cls_name
            return len(cls_name)

        def GetClientRect(self, hwnd_w, rect_ptr):
            w = win_by_hwnd.get(int(hwnd_w.value))
            if not w:
                return 0
            rect = rect_ptr._obj
            rect.left = 0
            rect.top = 0
            rect.right = w[5][0]
            rect.bottom = w[5][1]
            return 1

        def IsIconic(self, _hwnd_w):
            return 0

    api = CtypesWin32Api(user32=FakeUser32(), gdi32=SimpleNamespace(), kernel32=SimpleNamespace())
    monkeypatch.setattr(api, "_find_pids_by_name", lambda _proc: {4242})

    found = api.find_target("MuvLuvGGX.exe", "MUV-LUV GIRLS GARDEN X")
    assert found is not None
    assert found.hwnd == 202
    assert found.title == "マブラヴ ガールズガーデンX"
    assert found.client_size == (1920, 1080)


def test_ctypes_find_target_skips_console_window_and_prefers_unity_japanese_title(monkeypatch):
    windows = [
        (101, 4242, True, "MUV-LUV GIRLS GARDEN X", "ConsoleWindowClass", (960, 540)),
        (102, 4242, True, "MUV-LUV GIRLS GARDEN X", "PseudoConsoleWindow", (800, 600)),
        (202, 4242, True, "マブラヴ・ガールズガーデン", "UnityWndClass", (1920, 1080)),
    ]
    win_by_hwnd = {w[0]: w for w in windows}

    class FakeUser32:
        def SetProcessDPIAware(self):
            return 1

        def GetForegroundWindow(self):
            return 101

        def EnumWindows(self, cb, lparam):
            for hwnd, *_ in windows:
                if not cb(hwnd, lparam):
                    break
            return 1

        def IsWindowVisible(self, hwnd_w):
            w = win_by_hwnd.get(int(hwnd_w.value))
            return 1 if (w and w[2]) else 0

        def GetWindowThreadProcessId(self, hwnd_w, pid_ptr):
            w = win_by_hwnd.get(int(hwnd_w.value))
            if w and pid_ptr:
                pid_ptr._obj.value = w[1]
            return 1

        def GetWindowTextLengthW(self, hwnd_w):
            w = win_by_hwnd.get(int(hwnd_w.value))
            return len(w[3]) if w else 0

        def GetWindowTextW(self, hwnd_w, buf, _size):
            w = win_by_hwnd.get(int(hwnd_w.value))
            title = w[3] if w else ""
            buf.value = title
            return len(title)

        def GetClassNameW(self, hwnd_w, buf, _size):
            w = win_by_hwnd.get(int(hwnd_w.value))
            cls_name = w[4] if w else ""
            buf.value = cls_name
            return len(cls_name)

        def GetClientRect(self, hwnd_w, rect_ptr):
            w = win_by_hwnd.get(int(hwnd_w.value))
            if not w:
                return 0
            rect = rect_ptr._obj
            rect.left = 0
            rect.top = 0
            rect.right = w[5][0]
            rect.bottom = w[5][1]
            return 1

        def IsIconic(self, _hwnd_w):
            return 0

    api = CtypesWin32Api(user32=FakeUser32(), gdi32=SimpleNamespace(), kernel32=SimpleNamespace())
    monkeypatch.setattr(api, "_find_pids_by_name", lambda _proc: {4242})

    found = api.find_target("MuvLuvGGX.exe", "MUV-LUV GIRLS GARDEN X")
    assert found is not None
    assert found.hwnd == 202
    assert found.title == "マブラヴ・ガールズガーデン"
    assert found.client_size == (1920, 1080)
