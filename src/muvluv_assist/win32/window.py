"""Win32 window discovery, startup wake/z-order send-back, and PrintWindow capture."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import time
from typing import Any, Protocol

import numpy as np
from PIL import Image

from muvluv_assist.config import WindowConfig

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
HGDI_ERROR = ctypes.c_void_p(-1).value

SW_SHOWNOACTIVATE = 4
SW_RESTORE = 9

HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010

PW_CLIENTONLY = 0x00000001
PW_RENDERFULLCONTENT = 0x00000002
PW_CAPTURE_FLAGS = PW_CLIENTONLY | PW_RENDERFULLCONTENT  # 3

BI_RGB = 0
DIB_RGB_COLORS = 0

INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004

NON_BLACK_LUMA_THRESHOLD = 5.0

_CONSOLE_WINDOW_CLASSES = frozenset({"ConsoleWindowClass", "PseudoConsoleWindow"})


class PROCESSENTRY32W(ctypes.Structure):
    """Win32 PROCESSENTRY32W structure with 64-bit ULONG_PTR alignment."""

    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    """Win32 BITMAPINFOHEADER structure for GetDIBits."""

    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class RGBQUAD(ctypes.Structure):
    """Win32 RGBQUAD palette entry."""

    _fields_ = [
        ("rgbBlue", wintypes.BYTE),
        ("rgbGreen", wintypes.BYTE),
        ("rgbRed", wintypes.BYTE),
        ("rgbReserved", wintypes.BYTE),
    ]


class BITMAPINFO(ctypes.Structure):
    """Win32 BITMAPINFO structure for 32-bit DIB capture."""

    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", RGBQUAD * 1),
    ]


class MOUSEINPUT(ctypes.Structure):
    """Win32 MOUSEINPUT structure with 64-bit ULONG_PTR dwExtraInfo."""

    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    """Win32 KEYBDINPUT structure inside INPUT union."""

    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    """Win32 HARDWAREINPUT structure inside INPUT union."""

    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    """Win32 INPUT anonymous union containing mouse, keyboard, and hardware inputs."""

    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    """Win32 INPUT structure passed to SendInput."""

    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


@dataclass(frozen=True)
class WindowInfo:
    """Snapshot of target game window handle, process, and client geometry."""

    hwnd: int
    pid: int
    title: str
    iconic: bool
    foreground: bool
    client_size: tuple[int, int]


class WindowApi(Protocol):
    """Protocol for Win32 window lifecycle and PrintWindow capture operations."""

    def find_target(self, proc: str, title: str) -> WindowInfo | None: ...

    def get_foreground(self) -> int: ...

    def show_window(self, hwnd: int, cmd: int) -> None: ...

    def set_foreground(self, hwnd: int) -> None: ...

    def set_window_bottom(self, hwnd: int) -> None: ...

    def capture_printwindow(self, hwnd: int) -> Image.Image | None: ...


class InputApi(Protocol):
    """Protocol for Win32 foreground/cursor/SendInput operations."""

    def get_foreground(self) -> int: ...

    def get_cursor_pos(self) -> tuple[int, int]: ...

    def client_to_screen(self, hwnd: int, xy: tuple[int, int]) -> tuple[int, int]: ...

    def attach_set_foreground(self, hwnd: int) -> None: ...

    def restore_foreground(self, hwnd: int) -> None: ...

    def set_cursor_pos(self, xy: tuple[int, int]) -> None: ...

    def send_left_click(self, down_ms: int) -> None: ...


class Win32Api(WindowApi, InputApi, Protocol):
    """Combined Win32 protocol covering window lifecycle, capture, and input."""


def _configure_kernel32(kernel32: Any) -> None:
    """Declare 64-bit safe argtypes and restypes for kernel32 calls."""
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD


def _configure_gdi32(gdi32: Any) -> None:
    """Declare 64-bit safe argtypes and restypes for gdi32 calls."""
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.GetDIBits.argtypes = [
        wintypes.HDC,
        wintypes.HBITMAP,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.c_void_p,
        ctypes.POINTER(BITMAPINFO),
        wintypes.UINT,
    ]
    gdi32.GetDIBits.restype = ctypes.c_int


def _configure_user32(user32: Any) -> None:
    """Declare 64-bit safe argtypes and restypes for user32 calls."""
    user32.SetProcessDPIAware.argtypes = []
    user32.SetProcessDPIAware.restype = wintypes.BOOL
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.ClientToScreen.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.SetCursorPos.restype = wintypes.BOOL
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.AttachThreadInput.restype = wintypes.BOOL
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    user32.PrintWindow.restype = wintypes.BOOL


def _build_mouse_input(flags: int, dx: int = 0, dy: int = 0) -> INPUT:
    """Create a Win32 mouse INPUT record with the given MOUSEEVENTF_* flags."""
    return INPUT(
        type=INPUT_MOUSE,
        union=_INPUT_UNION(
            mi=MOUSEINPUT(
                dx=dx,
                dy=dy,
                mouseData=0,
                dwFlags=flags,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )


def _is_non_black_frame(img: Image.Image, threshold: float = NON_BLACK_LUMA_THRESHOLD) -> bool:
    """Return True when downscaled luminance mean exceeds threshold."""
    if img.width <= 0 or img.height <= 0:
        return False
    gray = img.resize((64, 36)).convert("L")
    mean_luma = float(np.asarray(gray, dtype=np.float32).mean())
    return mean_luma > threshold


class CtypesWin32Api:
    """Concrete 64-bit Win32 ctypes implementation of Win32Api."""

    def __init__(
        self,
        user32: Any | None = None,
        gdi32: Any | None = None,
        kernel32: Any | None = None,
    ) -> None:
        if user32 is None:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            _configure_user32(user32)
        if gdi32 is None:
            gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
            _configure_gdi32(gdi32)
        if kernel32 is None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            _configure_kernel32(kernel32)

        self._user32 = user32
        self._gdi32 = gdi32
        self._kernel32 = kernel32
        self._user32.SetProcessDPIAware()

    def _find_pids_by_name(self, process_name: str) -> set[int]:
        target = process_name.strip().lower()
        if not target:
            return set()
        snap = self._kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            err = ctypes.get_last_error()
            raise ctypes.WinError(err) if err else OSError("CreateToolhelp32Snapshot failed")

        pids: set[int] = set()
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            if self._kernel32.Process32FirstW(snap, ctypes.byref(entry)):
                while True:
                    if entry.szExeFile.lower() == target:
                        pids.add(int(entry.th32ProcessID))
                    if not self._kernel32.Process32NextW(snap, ctypes.byref(entry)):
                        break
        finally:
            self._kernel32.CloseHandle(snap)
        return pids

    def _get_window_text(self, hwnd_w: wintypes.HWND) -> str:
        length = self._user32.GetWindowTextLengthW(hwnd_w)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        self._user32.GetWindowTextW(hwnd_w, buf, length + 1)
        return buf.value

    def _get_class_name(self, hwnd_w: wintypes.HWND) -> str:
        buf = ctypes.create_unicode_buffer(256)
        self._user32.GetClassNameW(hwnd_w, buf, 256)
        return buf.value

    def _get_client_size(self, hwnd_w: wintypes.HWND) -> tuple[int, int]:
        rect = wintypes.RECT()
        if not self._user32.GetClientRect(hwnd_w, ctypes.byref(rect)):
            return (0, 0)
        return (max(0, int(rect.right - rect.left)), max(0, int(rect.bottom - rect.top)))

    def find_target(self, proc: str, title: str) -> WindowInfo | None:
        """Locate the visible top-level window matching `proc` and optional `title`."""
        pids = self._find_pids_by_name(proc)
        if not pids:
            return None

        title_filter = title.strip().lower()
        fg_hwnd = self.get_foreground()

        def _collect_matches(active_title_filter: str) -> list[tuple[int, bool, WindowInfo]]:
            found: list[tuple[int, bool, WindowInfo]] = []

            def _enum_cb(hwnd_val: int | None, _lparam: int) -> bool:
                try:
                    if not hwnd_val:
                        return True
                    hwnd_int = int(hwnd_val)
                    hwnd_w = wintypes.HWND(hwnd_int)
                    if not self._user32.IsWindowVisible(hwnd_w):
                        return True

                    pid_val = wintypes.DWORD(0)
                    self._user32.GetWindowThreadProcessId(hwnd_w, ctypes.byref(pid_val))
                    if int(pid_val.value) not in pids:
                        return True

                    win_class = self._get_class_name(hwnd_w)
                    if win_class in _CONSOLE_WINDOW_CLASSES:
                        return True

                    win_title = self._get_window_text(hwnd_w)
                    if active_title_filter and active_title_filter not in win_title.lower():
                        return True

                    client_size = self._get_client_size(hwnd_w)
                    iconic = bool(self._user32.IsIconic(hwnd_w))

                    is_unity = win_class == "UnityWndClass"
                    score = 0
                    if is_unity:
                        score += 20
                    if active_title_filter and win_title.lower() == active_title_filter:
                        score += 4
                    if client_size[0] > 0 and client_size[1] > 0:
                        score += 1

                    found.append(
                        (
                            score,
                            is_unity,
                            WindowInfo(
                                hwnd=hwnd_int,
                                pid=int(pid_val.value),
                                title=win_title,
                                iconic=iconic,
                                foreground=(fg_hwnd == hwnd_int),
                                client_size=client_size,
                            ),
                        )
                    )
                except Exception:
                    return True
                return True

            cb = WNDENUMPROC(_enum_cb)
            self._user32.EnumWindows(cb, 0)
            return found

        matches = _collect_matches(title_filter)
        if title_filter and (not matches or not any(is_unity for _, is_unity, _ in matches)):
            fallback_matches = _collect_matches("")
            unity_fallback = [item for item in fallback_matches if item[1]]
            if unity_fallback:
                matches = unity_fallback
            elif not matches:
                matches = fallback_matches
        if not matches:
            return None
        matches.sort(key=lambda item: item[0], reverse=True)
        return matches[0][2]

    def get_foreground(self) -> int:
        """Return current foreground window HWND as int (0 if none)."""
        return int(self._user32.GetForegroundWindow() or 0)

    def show_window(self, hwnd: int, cmd: int) -> None:
        """Call ShowWindow on `hwnd` with `cmd` (e.g., SW_SHOWNOACTIVATE or SW_RESTORE)."""
        self._user32.ShowWindow(wintypes.HWND(hwnd), int(cmd))

    def _attach_and_set_foreground(self, hwnd_int: int) -> bool:
        hwnd_w = wintypes.HWND(hwnd_int)
        fg_int = self.get_foreground()
        if fg_int == hwnd_int:
            return True

        cur_tid = int(self._kernel32.GetCurrentThreadId())
        fg_tid = (
            int(self._user32.GetWindowThreadProcessId(wintypes.HWND(fg_int), None))
            if fg_int
            else 0
        )
        target_tid = int(self._user32.GetWindowThreadProcessId(hwnd_w, None))

        attached: list[int] = []
        try:
            for tid in (fg_tid, target_tid):
                if tid and tid != cur_tid and tid not in attached:
                    if self._user32.AttachThreadInput(cur_tid, tid, True):
                        attached.append(tid)
            return bool(self._user32.SetForegroundWindow(hwnd_w))
        finally:
            for tid in reversed(attached):
                self._user32.AttachThreadInput(cur_tid, tid, False)

    def set_foreground(self, hwnd: int) -> None:
        """Bring `hwnd` to foreground safely via AttachThreadInput when valid."""
        if not hwnd:
            return
        hwnd_w = wintypes.HWND(hwnd)
        if not self._user32.IsWindow(hwnd_w):
            return
        self._attach_and_set_foreground(int(hwnd))

    def set_window_bottom(self, hwnd: int) -> None:
        """Send `hwnd` behind active non-topmost windows without activating it."""
        if not hwnd:
            return
        self._user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(HWND_BOTTOM),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )

    def capture_printwindow(self, hwnd: int) -> Image.Image | None:
        """Capture `hwnd` client area via PrintWindow(PW_CLIENTONLY | PW_RENDERFULLCONTENT)."""
        if not hwnd:
            return None
        hwnd_w = wintypes.HWND(hwnd)
        if not self._user32.IsWindow(hwnd_w) or self._user32.IsIconic(hwnd_w):
            return None

        width, height = self._get_client_size(hwnd_w)
        if width <= 0 or height <= 0:
            return None

        hwnd_dc = None
        mem_dc = None
        bitmap = None
        old_obj = None
        try:
            hwnd_dc = self._user32.GetDC(hwnd_w)
            if not hwnd_dc:
                return None
            mem_dc = self._gdi32.CreateCompatibleDC(hwnd_dc)
            if not mem_dc:
                return None
            bitmap = self._gdi32.CreateCompatibleBitmap(hwnd_dc, width, height)
            if not bitmap:
                return None
            old_obj = self._gdi32.SelectObject(mem_dc, bitmap)
            if not old_obj or old_obj == HGDI_ERROR:
                old_obj = None
                return None

            if not self._user32.PrintWindow(hwnd_w, mem_dc, PW_CAPTURE_FLAGS):
                return None

            # Deselect bitmap before calling GetDIBits per Win32 GDI rules.
            self._gdi32.SelectObject(mem_dc, old_obj)
            old_obj = None

            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = width
            bmi.bmiHeader.biHeight = -height
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = BI_RGB

            buf = (ctypes.c_ubyte * (width * height * 4))()
            scanlines = self._gdi32.GetDIBits(
                mem_dc,
                bitmap,
                0,
                height,
                buf,
                ctypes.byref(bmi),
                DIB_RGB_COLORS,
            )
            if scanlines == 0:
                return None

            return Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1).copy()
        finally:
            if mem_dc and old_obj:
                self._gdi32.SelectObject(mem_dc, old_obj)
            if bitmap:
                self._gdi32.DeleteObject(bitmap)
            if mem_dc:
                self._gdi32.DeleteDC(mem_dc)
            if hwnd_dc:
                self._user32.ReleaseDC(hwnd_w, hwnd_dc)

    def get_cursor_pos(self) -> tuple[int, int]:
        """Return current desktop cursor coordinates `(x, y)`."""
        pt = wintypes.POINT()
        if not self._user32.GetCursorPos(ctypes.byref(pt)):
            err = ctypes.get_last_error()
            raise ctypes.WinError(err) if err else OSError("GetCursorPos failed")
        return (int(pt.x), int(pt.y))

    def set_cursor_pos(self, xy: tuple[int, int]) -> None:
        """Move desktop cursor to screen coordinates `(x, y)`."""
        if not self._user32.SetCursorPos(int(xy[0]), int(xy[1])):
            err = ctypes.get_last_error()
            raise ctypes.WinError(err) if err else OSError("SetCursorPos failed")

    def client_to_screen(self, hwnd: int, xy: tuple[int, int]) -> tuple[int, int]:
        """Convert client coordinates relative to `hwnd` into desktop screen coordinates."""
        pt = wintypes.POINT(int(xy[0]), int(xy[1]))
        if not self._user32.ClientToScreen(wintypes.HWND(hwnd), ctypes.byref(pt)):
            err = ctypes.get_last_error()
            raise ctypes.WinError(err) if err else OSError("ClientToScreen failed")
        return (int(pt.x), int(pt.y))

    def attach_set_foreground(self, hwnd: int) -> None:
        """Focus `hwnd` via AttachThreadInput and raise OSError if focus did not move."""
        if not hwnd:
            raise OSError("Invalid window handle 0")
        hwnd_w = wintypes.HWND(hwnd)
        if not self._user32.IsWindow(hwnd_w):
            raise OSError(f"Window hwnd={hwnd} does not exist")
        ok = self._attach_and_set_foreground(int(hwnd))
        if not ok and self.get_foreground() != int(hwnd):
            time.sleep(0.015)
            ok = self._attach_and_set_foreground(int(hwnd))
        if not ok and self.get_foreground() != int(hwnd):
            raise OSError(f"Failed to set foreground window to hwnd={hwnd}")

    def restore_foreground(self, hwnd: int) -> None:
        """Restore foreground to previous window `hwnd` if it still exists."""
        self.set_foreground(hwnd)

    def send_left_click(self, down_ms: int) -> None:
        """Inject left mouse down/up pair via SendInput with guaranteed LEFTUP."""
        down = _build_mouse_input(MOUSEEVENTF_LEFTDOWN)
        if self._user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT)) != 1:
            err = ctypes.get_last_error()
            raise ctypes.WinError(err) if err else OSError("SendInput(LEFTDOWN) failed")

        up_error: OSError | None = None
        try:
            if down_ms > 0:
                time.sleep(down_ms / 1000.0)
        finally:
            up = _build_mouse_input(MOUSEEVENTF_LEFTUP)
            if self._user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT)) != 1:
                err = ctypes.get_last_error()
                up_error = ctypes.WinError(err) if err else OSError("SendInput(LEFTUP) failed")

        if up_error is not None:
            raise up_error

    def is_user_active(self, idle_threshold_ms: int = 350) -> bool:
        """Return True if a mouse button is held or user input occurred within `idle_threshold_ms`."""
        vk_lbutton = 0x01
        vk_rbutton = 0x02
        if (self._user32.GetAsyncKeyState(vk_lbutton) & 0x8000) or (
            self._user32.GetAsyncKeyState(vk_rbutton) & 0x8000
        ):
            return True

        class _LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not self._user32.GetLastInputInfo(ctypes.byref(lii)):
            return False
        tick_now = self._kernel32.GetTickCount() & 0xFFFFFFFF
        elapsed_ms = (tick_now - lii.dwTime) & 0xFFFFFFFF
        return elapsed_ms < idle_threshold_ms

    def cloak_window(self, hwnd: int) -> int | None:
        """Set `WS_EX_LAYERED` + `LWA_ALPHA=1` on `hwnd`, returning previous exstyle."""
        gwl_exstyle = -20
        ws_ex_layered = 0x00080000
        lwa_alpha = 0x00000002
        prev_exstyle = int(self._user32.GetWindowLongW(hwnd, gwl_exstyle))
        if not (prev_exstyle & ws_ex_layered):
            self._user32.SetWindowLongW(hwnd, gwl_exstyle, prev_exstyle | ws_ex_layered)
        self._user32.SetLayeredWindowAttributes(hwnd, 0, 1, lwa_alpha)
        return prev_exstyle

    def uncloak_window(self, hwnd: int, prev_exstyle: int | None) -> None:
        """Restore `hwnd` opacity to 255 and restore `prev_exstyle` if it lacked `WS_EX_LAYERED`."""
        gwl_exstyle = -20
        ws_ex_layered = 0x00080000
        lwa_alpha = 0x00000002
        self._user32.SetLayeredWindowAttributes(hwnd, 0, 255, lwa_alpha)
        if prev_exstyle is not None and not (prev_exstyle & ws_ex_layered):
            self._user32.SetWindowLongW(hwnd, gwl_exstyle, prev_exstyle)

    def get_window_rect(self, hwnd: int) -> tuple[int, int, int, int]:
        """Return outer window `(left, top, right, bottom)` in screen coordinates."""
        rect = wintypes.RECT()
        self._user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))

    def move_window(self, hwnd: int, x: int, y: int) -> None:
        """Move `hwnd` to `(x, y)` without resizing, activating, or changing z-order."""
        swp_nosize = 0x0001
        swp_nozorder = 0x0004
        swp_noactivate = 0x0010
        self._user32.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0, swp_nosize | swp_nozorder | swp_noactivate)

    def ensure_unmaximized(
        self, hwnd: int, force_client_size: tuple[int, int] | None = None
    ) -> None:
        """Restore `hwnd` if maximized and optionally resize its client area."""
        sw_restore = 9
        if self._user32.IsZoomed(hwnd):
            self._user32.ShowWindow(hwnd, sw_restore)
        if force_client_size is not None:
            target_w, target_h = force_client_size
            wrect = wintypes.RECT()
            crect = wintypes.RECT()
            self._user32.GetWindowRect(hwnd, ctypes.byref(wrect))
            self._user32.GetClientRect(hwnd, ctypes.byref(crect))
            chrome_w = (wrect.right - wrect.left) - (crect.right - crect.left)
            chrome_h = (wrect.bottom - wrect.top) - (crect.bottom - crect.top)
            swp_nomove = 0x0002
            swp_nozorder = 0x0004
            swp_noactivate = 0x0010
            self._user32.SetWindowPos(
                hwnd,
                0,
                0,
                0,
                int(target_w + chrome_w),
                int(target_h + chrome_h),
                swp_nomove | swp_nozorder | swp_noactivate,
            )

    def send_mouse_nudge(self, dx: int = 1, dy: int = 0) -> None:
        """Send a 1px relative mouse move and back so Unity updates its hover raycast."""
        mouseeventf_move = 0x0001
        fwd = _build_mouse_input(mouseeventf_move, dx=dx, dy=dy)
        back = _build_mouse_input(mouseeventf_move, dx=-dx, dy=-dy)
        self._user32.SendInput(1, ctypes.byref(fwd), ctypes.sizeof(INPUT))
        self._user32.SendInput(1, ctypes.byref(back), ctypes.sizeof(INPUT))

    def clip_cursor(self, rect: tuple[int, int, int, int] | None) -> None:
        """Confine cursor to `(left, top, right, bottom)` or pass `None` to release."""
        if rect is None:
            self._user32.ClipCursor(None)
            return
        r = wintypes.RECT(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))
        self._user32.ClipCursor(ctypes.byref(r))

    def get_root_window_at_point(self, x: int, y: int) -> int:
        """Return the root HWND at screen `(x, y)` via `WindowFromPoint` + `GetAncestor(GA_ROOT)`."""
        ga_root = 2
        pt = wintypes.POINT(int(x), int(y))
        hit_hwnd = int(self._user32.WindowFromPoint(pt) or 0)
        if not hit_hwnd:
            return 0
        root_hwnd = int(self._user32.GetAncestor(hit_hwnd, ga_root) or 0)
        return root_hwnd or hit_hwnd


class GameWindowController:
    """Manages target game window discovery, startup wake/send-back, and capture."""

    def __init__(
        self,
        cfg: WindowConfig,
        api: WindowApi | None = None,
        wake_settle_sec: float = 0.2,
    ) -> None:
        self.cfg = cfg
        self._api: WindowApi = api if api is not None else CtypesWin32Api()
        self._wake_settle_sec = wake_settle_sec

    def find_window(self) -> WindowInfo | None:
        """Find the configured game window or return None if unavailable."""
        return self._api.find_target(self.cfg.process_name, self.cfg.window_title)

    def capture_rgb(self, hwnd: int) -> Image.Image | None:
        """Capture client area of `hwnd` as an RGB Pillow Image, or None on failure."""
        img = self._api.capture_printwindow(hwnd)
        if img is None:
            return None
        if img.mode != "RGB":
            return img.convert("RGB")
        return img

    def wake_and_send_back(self, max_attempts: int = 3) -> Image.Image:
        """Ensure target window renders non-black frames, then restore user focus & z-order."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

        info = self.find_window()
        if info is None:
            raise RuntimeError(
                f"Target window not found (process={self.cfg.process_name!r}, "
                f"title={self.cfg.window_title!r})"
            )

        if not info.iconic:
            initial = self.capture_rgb(info.hwnd)
            if initial is not None and _is_non_black_frame(initial):
                if not info.foreground:
                    self._api.set_window_bottom(info.hwnd)
                return initial

        prev_fg = self._api.get_foreground()
        try:
            for attempt in range(max_attempts):
                if attempt == 0:
                    self._api.show_window(info.hwnd, SW_SHOWNOACTIVATE)
                else:
                    if info.iconic or attempt >= 2:
                        self._api.show_window(info.hwnd, SW_RESTORE)
                    self._api.set_foreground(info.hwnd)

                if self._wake_settle_sec > 0:
                    time.sleep(self._wake_settle_sec)

                frame = self.capture_rgb(info.hwnd)
                if frame is not None and _is_non_black_frame(frame):
                    return frame

            raise RuntimeError(
                f"Window hwnd={info.hwnd} failed to render a non-black frame "
                f"within {max_attempts} attempts"
            )
        finally:
            try:
                if prev_fg and prev_fg != info.hwnd:
                    self._api.set_foreground(prev_fg)
            finally:
                if not prev_fg or prev_fg != info.hwnd:
                    self._api.set_window_bottom(info.hwnd)
