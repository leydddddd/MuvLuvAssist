"""One-click installer helpers for the BepInEx 6 MuvLuvBridge.dll plugin."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

GAME_EXE_NAME = "muv_luv_girlsgardenx_cl.exe"
BRIDGE_DLL_NAME = "MuvLuvBridge.dll"
BEPINEX_IL2CPP_VERSION = "6.0.0-be.793"
BEPINEX_IL2CPP_URL = (
    "https://builds.bepinex.dev/projects/bepinex_be/793/"
    "BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.793%2Bdbc82f0.zip"
)
BEPINEX_ZIP_NAMES = (
    "BepInEx-Unity.IL2CPP-win-x64.zip",
    "BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.793+dbc82f0.zip",
)

_BRIDGE_REL_RELEASE = Path("bridge_plugin") / "bin" / "Release" / "net6.0" / BRIDGE_DLL_NAME
_BRIDGE_REL_DEBUG = Path("bridge_plugin") / "bin" / "Debug" / "net6.0" / BRIDGE_DLL_NAME


@dataclass(frozen=True)
class BepInExStatus:
    """Inspection result for a game directory's BepInEx 6 and bridge plugin state."""

    game_dir_exists: bool
    game_exe_found: bool
    bepinex_installed: bool
    plugins_dir: Path
    bridge_installed: bool
    bridge_path: Path | None


@dataclass(frozen=True)
class InstallResult:
    """Result of installing or updating MuvLuvBridge.dll."""

    ok: bool
    message: str
    dest_path: Path | None = None


def find_bundled_bridge_dll(search_roots: list[Path] | None = None) -> Path | None:
    """Locate ``MuvLuvBridge.dll`` in bundled/release or local build outputs.

    Search order when ``search_roots`` is omitted:
    1. ``sys._MEIPASS / "MuvLuvBridge.dll"`` (when frozen)
    2. ``Path(sys.executable).parent / "MuvLuvBridge.dll"`` (when frozen)
    3. Repo ``bridge_plugin/bin/Release/net6.0/MuvLuvBridge.dll``
    4. Repo ``bridge_plugin/bin/Debug/net6.0/MuvLuvBridge.dll``
    """
    candidates: list[Path] = []

    if search_roots is not None:
        for root in search_roots:
            base = Path(root)
            candidates.append(base / BRIDGE_DLL_NAME)
            candidates.append(base / _BRIDGE_REL_RELEASE)
            candidates.append(base / _BRIDGE_REL_DEBUG)
    else:
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / BRIDGE_DLL_NAME)
            candidates.append(Path(sys.executable).resolve().parent / BRIDGE_DLL_NAME)

        repo_roots: list[Path] = []
        try:
            repo_roots.append(Path(__file__).resolve().parents[2])
        except IndexError:
            pass
        repo_roots.append(Path.cwd())

        seen_roots: set[Path] = set()
        for root in repo_roots:
            resolved = root.resolve()
            if resolved in seen_roots:
                continue
            seen_roots.add(resolved)
            candidates.append(resolved / _BRIDGE_REL_RELEASE)
            candidates.append(resolved / _BRIDGE_REL_DEBUG)

    seen_paths: set[Path] = set()
    for candidate in candidates:
        if candidate in seen_paths:
            continue
        seen_paths.add(candidate)
        if candidate.is_file():
            return candidate
    return None


def _detect_running_game_dir() -> Path | None:
    """Return the parent directory of a running ``muv_luv_girlsgardenx_cl.exe`` process."""
    if os.name != "nt":
        return None

    TH32CS_SNAPPROCESS = 0x00000002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    MAX_PATH = 260

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * MAX_PATH),
        ]

    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32FirstW.restype = wintypes.BOOL
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32NextW.restype = wintypes.BOOL
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == INVALID_HANDLE_VALUE:
            return None

        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            has_entry = bool(kernel32.Process32FirstW(snapshot, ctypes.byref(entry)))
            target = GAME_EXE_NAME.lower()
            while has_entry:
                if entry.szExeFile.lower() == target:
                    proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, entry.th32ProcessID)
                    if proc:
                        try:
                            buf_len = wintypes.DWORD(32768)
                            buf = ctypes.create_unicode_buffer(buf_len.value)
                            if kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(buf_len)):
                                exe_path = Path(buf.value)
                                if exe_path.parent.is_dir():
                                    return exe_path.parent
                        finally:
                            kernel32.CloseHandle(proc)
                has_entry = bool(kernel32.Process32NextW(snapshot, ctypes.byref(entry)))
        finally:
            kernel32.CloseHandle(snapshot)
    except Exception:
        return None
    return None


def _common_game_dir_candidates() -> list[Path]:
    """Return common Steam, DMM, and default install directories to probe."""
    candidates: list[Path] = []
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    local_app_data = os.environ.get("LOCALAPPDATA", "")

    steam_folder_names = (
        "Muv-Luv Girls Garden X",
        "Muv-Luv Girls Garden",
        "MuvLuvGGX",
    )
    for steam_base in (
        Path(program_files_x86) / "Steam" / "steamapps" / "common",
        Path(program_files) / "Steam" / "steamapps" / "common",
        Path(r"D:\SteamLibrary\steamapps\common"),
        Path(r"E:\SteamLibrary\steamapps\common"),
    ):
        for name in steam_folder_names:
            candidates.append(steam_base / name)

    for drive in ("C:", "D:", "E:"):
        candidates.append(Path(f"{drive}\\Games\\MuvLuvGGX"))
        candidates.append(Path(f"{drive}\\Games\\Muv-Luv Girls Garden X"))
        candidates.append(Path(f"{drive}\\DMMGamePlayer\\Games\\MuvLuvGGX"))
        candidates.append(Path(f"{drive}\\DMMGamePlayer\\Games\\Muv-Luv Girls Garden X"))

    if local_app_data:
        candidates.append(Path(local_app_data) / "DMMGamePlayer" / "Games" / "MuvLuvGGX")
        candidates.append(Path(local_app_data) / "DMMGamePlayer" / "Games" / "Muv-Luv Girls Garden X")

    return candidates


def detect_game_dir() -> Path | None:
    """Detect the Muv-Luv Girls Garden X install directory.

    Checks a running ``muv_luv_girlsgardenx_cl.exe`` process first, then falls back
    to common Steam/DMM/default install directories containing the game executable.
    """
    running = _detect_running_game_dir()
    if running is not None:
        return running

    for candidate in _common_game_dir_candidates():
        try:
            if (candidate / GAME_EXE_NAME).is_file():
                return candidate
        except OSError:
            continue
    return None


def inspect_bepinex_status(game_dir: Path) -> BepInExStatus:
    """Inspect whether BepInEx 6 and ``MuvLuvBridge.dll`` are present in ``game_dir``."""
    game_path = Path(game_dir)
    game_dir_exists = game_path.is_dir()
    game_exe_found = (game_path / GAME_EXE_NAME).is_file() if game_dir_exists else False

    bepinex_dir = game_path / "BepInEx"
    has_doorstop = (
        (game_path / "winhttp.dll").is_file()
        or (game_path / "doorstop_config.ini").is_file()
    )
    bepinex_installed = game_dir_exists and bepinex_dir.is_dir() and has_doorstop

    plugins_dir = bepinex_dir / "plugins"
    candidate_bridge = plugins_dir / BRIDGE_DLL_NAME
    bridge_installed = candidate_bridge.is_file()
    bridge_path = candidate_bridge if bridge_installed else None

    return BepInExStatus(
        game_dir_exists=game_dir_exists,
        game_exe_found=game_exe_found,
        bepinex_installed=bepinex_installed,
        plugins_dir=plugins_dir,
        bridge_installed=bridge_installed,
        bridge_path=bridge_path,
    )


def find_bundled_bepinex_zip(search_roots: list[Path] | None = None) -> Path | None:
    """Locate a bundled BepInEx 6 Unity.IL2CPP x64 zip archive, if shipped locally."""
    roots: list[Path] = []
    if search_roots is not None:
        roots.extend(Path(r) for r in search_roots)
    else:
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                roots.append(Path(meipass))
            roots.append(Path(sys.executable).resolve().parent)
        try:
            roots.append(Path(__file__).resolve().parents[2])
        except IndexError:
            pass
        roots.append(Path.cwd())

    seen: set[Path] = set()
    for root in roots:
        resolved = root.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        for name in BEPINEX_ZIP_NAMES:
            candidate = resolved / name
            if candidate.is_file():
                return candidate
    return None


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    """Extract zip members into ``dest_dir``, rejecting path-traversal entries."""
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(archive_path, "r") as zf:
        for member in zf.infolist():
            target = (dest_resolved / member.filename).resolve()
            if dest_resolved != target and dest_resolved not in target.parents:
                raise ValueError(f"Unsafe zip entry outside target directory: {member.filename}")
        zf.extractall(dest_resolved)


def install_bepinex(
    game_dir: Path,
    archive_path: Path | None = None,
    download_url: str = BEPINEX_IL2CPP_URL,
    timeout_sec: float = 60.0,
) -> InstallResult:
    """Install BepInEx 6 (Unity.IL2CPP x64) into ``game_dir`` from a local zip or official URL."""
    game_path = Path(game_dir)
    if not game_path.is_dir():
        return InstallResult(
            ok=False,
            message=f"Selected game directory does not exist: {game_path}",
            dest_path=None,
        )

    local_zip = Path(archive_path) if archive_path is not None else find_bundled_bepinex_zip()
    tmp_zip: Path | None = None
    try:
        if local_zip is not None and local_zip.is_file():
            zip_to_extract = local_zip
        else:
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": "MuvLuvAssist-BridgeInstaller"},
            )
            fd, tmp_name = tempfile.mkstemp(prefix="bepinex6_", suffix=".zip")
            os.close(fd)
            tmp_zip = Path(tmp_name)
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp, tmp_zip.open("wb") as out:
                shutil.copyfileobj(resp, out)
            zip_to_extract = tmp_zip

        _safe_extract_zip(zip_to_extract, game_path)
    except (urllib.error.URLError, OSError, zipfile.BadZipFile, ValueError) as exc:
        return InstallResult(
            ok=False,
            message=f"Failed to install BepInEx 6 ({BEPINEX_IL2CPP_VERSION}) into {game_path}: {exc}",
            dest_path=None,
        )
    finally:
        if tmp_zip is not None:
            try:
                tmp_zip.unlink(missing_ok=True)
            except OSError:
                pass

    return InstallResult(
        ok=True,
        message=f"Installed BepInEx 6 ({BEPINEX_IL2CPP_VERSION}) into {game_path}.",
        dest_path=game_path / "BepInEx",
    )


def install_bridge_plugin(
    game_dir: Path,
    source_dll: Path | None = None,
    *,
    auto_install_bepinex: bool = False,
    bepinex_zip: Path | None = None,
) -> InstallResult:
    """Install or update ``MuvLuvBridge.dll`` into ``<game_dir>/BepInEx/plugins``."""
    game_path = Path(game_dir)
    status = inspect_bepinex_status(game_path)

    if not status.game_dir_exists:
        return InstallResult(
            ok=False,
            message=f"Selected game directory does not exist: {game_path}",
            dest_path=None,
        )

    resolved_dll = Path(source_dll) if source_dll is not None else find_bundled_bridge_dll()
    if resolved_dll is None or not resolved_dll.is_file():
        return InstallResult(
            ok=False,
            message=(
                f"Could not locate {BRIDGE_DLL_NAME}. "
                "Build bridge_plugin/MuvLuvBridge.csproj (Release) or run from a packaged release."
            ),
            dest_path=None,
        )

    bepinex_installed_now = False
    if not status.bepinex_installed:
        if auto_install_bepinex:
            bep_res = install_bepinex(game_path, archive_path=bepinex_zip)
            if not bep_res.ok:
                return bep_res
            bepinex_installed_now = True
            status = inspect_bepinex_status(game_path)
        else:
            return InstallResult(
                ok=False,
                message=(
                    f"BepInEx 6 (Unity.IL2CPP x64) was not detected in {game_path}. "
                    "Please install BepInEx 6 (Unity.IL2CPP x64) into the game folder first, then try again."
                ),
                dest_path=None,
            )

    dest_path = status.plugins_dir / BRIDGE_DLL_NAME
    try:
        status.plugins_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(resolved_dll, dest_path)
    except OSError as exc:
        return InstallResult(
            ok=False,
            message=f"Failed to copy {BRIDGE_DLL_NAME} to {dest_path}: {exc}",
            dest_path=None,
        )

    prefix = f"Installed BepInEx 6 ({BEPINEX_IL2CPP_VERSION}) and " if bepinex_installed_now else "Installed "
    return InstallResult(
        ok=True,
        message=(
            f"{prefix}{BRIDGE_DLL_NAME} to {dest_path}.\n"
            "Please restart Muv-Luv Girls Garden X for the bridge plugin to take effect."
        ),
        dest_path=dest_path,
    )


def uninstall_bridge_plugin(game_dir: Path, *, remove_bepinex: bool = False) -> InstallResult:
    """Remove ``MuvLuvBridge.dll`` (and optionally BepInEx 6 Doorstop files) from ``game_dir``."""
    game_path = Path(game_dir)
    if not game_path.is_dir():
        return InstallResult(
            ok=False,
            message=f"Selected game directory does not exist: {game_path}",
            dest_path=None,
        )

    removed: list[str] = []
    try:
        plugin_path = game_path / "BepInEx" / "plugins" / BRIDGE_DLL_NAME
        if plugin_path.is_file():
            plugin_path.unlink()
            removed.append(BRIDGE_DLL_NAME)

        if remove_bepinex:
            for fname in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
                fpath = game_path / fname
                if fpath.is_file():
                    fpath.unlink()
                    removed.append(fname)
            bep_dir = game_path / "BepInEx"
            if bep_dir.is_dir():
                shutil.rmtree(bep_dir)
                removed.append("BepInEx/")
    except OSError as exc:
        return InstallResult(
            ok=False,
            message=f"Failed to uninstall bridge files from {game_path}: {exc}",
            dest_path=None,
        )

    if not removed:
        return InstallResult(
            ok=True,
            message=f"No bridge plugin files were found in {game_path}.",
            dest_path=None,
        )

    return InstallResult(
        ok=True,
        message=f"Removed {', '.join(removed)} from {game_path}.",
        dest_path=game_path,
    )
