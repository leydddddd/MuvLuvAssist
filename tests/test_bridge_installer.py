"""Unit tests for the one-click MuvLuvBridge.dll installer helpers."""

from __future__ import annotations

from pathlib import Path
import sys

from muvluv_assist import bridge_installer
from muvluv_assist.bridge_installer import (
    BRIDGE_DLL_NAME,
    GAME_EXE_NAME,
    detect_game_dir,
    find_bundled_bridge_dll,
    inspect_bepinex_status,
    install_bridge_plugin,
)


def _touch(path: Path, data: bytes = b"stub") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_find_bundled_bridge_dll_prefers_meipass_then_exe_when_frozen(tmp_path: Path, monkeypatch):
    meipass_dir = tmp_path / "meipass"
    exe_dir = tmp_path / "exe_dir"
    meipass_dll = _touch(meipass_dir / BRIDGE_DLL_NAME, b"meipass")
    exe_dll = _touch(exe_dir / BRIDGE_DLL_NAME, b"exe")
    fake_exe = _touch(exe_dir / "MuvLuvAssist.exe", b"exe")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass_dir), raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))

    assert find_bundled_bridge_dll() == meipass_dll

    # Remove _MEIPASS copy -> falls back to exe directory
    meipass_dll.unlink()
    assert find_bundled_bridge_dll() == exe_dll


def test_find_bundled_bridge_dll_search_roots_order_and_missing(tmp_path: Path):
    root = tmp_path / "repo"
    assert find_bundled_bridge_dll(search_roots=[root]) is None

    debug_dll = _touch(root / "bridge_plugin" / "bin" / "Debug" / "net6.0" / BRIDGE_DLL_NAME, b"dbg")
    assert find_bundled_bridge_dll(search_roots=[root]) == debug_dll

    release_dll = _touch(root / "bridge_plugin" / "bin" / "Release" / "net6.0" / BRIDGE_DLL_NAME, b"rel")
    assert find_bundled_bridge_dll(search_roots=[root]) == release_dll

    root_dll = _touch(root / BRIDGE_DLL_NAME, b"top")
    assert find_bundled_bridge_dll(search_roots=[root]) == root_dll


def test_inspect_bepinex_status_variants(tmp_path: Path):
    missing_dir = tmp_path / "does_not_exist"
    st_missing = inspect_bepinex_status(missing_dir)
    assert st_missing.game_dir_exists is False
    assert st_missing.game_exe_found is False
    assert st_missing.bepinex_installed is False
    assert st_missing.bridge_installed is False
    assert st_missing.bridge_path is None

    # Directory exists, game exe present, no BepInEx yet
    game_dir = tmp_path / "game"
    game_dir.mkdir()
    _touch(game_dir / GAME_EXE_NAME)
    st_no_bep = inspect_bepinex_status(game_dir)
    assert st_no_bep.game_dir_exists is True
    assert st_no_bep.game_exe_found is True
    assert st_no_bep.bepinex_installed is False
    assert st_no_bep.plugins_dir == game_dir / "BepInEx" / "plugins"
    assert st_no_bep.bridge_installed is False
    assert st_no_bep.bridge_path is None

    # BepInEx folder + winhttp.dll -> installed, no bridge DLL yet
    (game_dir / "BepInEx").mkdir()
    _touch(game_dir / "winhttp.dll")
    st_bep = inspect_bepinex_status(game_dir)
    assert st_bep.bepinex_installed is True
    assert st_bep.bridge_installed is False
    assert st_bep.bridge_path is None

    # doorstop_config.ini alone (without winhttp.dll) + bridge DLL installed
    (game_dir / "winhttp.dll").unlink()
    _touch(game_dir / "doorstop_config.ini")
    installed_dll = _touch(game_dir / "BepInEx" / "plugins" / BRIDGE_DLL_NAME)
    st_full = inspect_bepinex_status(game_dir)
    assert st_full.bepinex_installed is True
    assert st_full.bridge_installed is True
    assert st_full.bridge_path == installed_dll


def test_install_bridge_plugin_success(tmp_path: Path):
    game_dir = tmp_path / "game"
    (game_dir / "BepInEx").mkdir(parents=True)
    _touch(game_dir / "winhttp.dll")
    src_dll = _touch(tmp_path / "build" / BRIDGE_DLL_NAME, b"bridge-payload-v1")

    result = install_bridge_plugin(game_dir, source_dll=src_dll)
    expected_dest = game_dir / "BepInEx" / "plugins" / BRIDGE_DLL_NAME

    assert result.ok is True
    assert result.dest_path == expected_dest
    assert expected_dest.is_file()
    assert expected_dest.read_bytes() == b"bridge-payload-v1"
    assert "restart" in result.message.lower()


def test_install_bridge_plugin_missing_bepinex(tmp_path: Path):
    game_dir = tmp_path / "game_no_bep"
    game_dir.mkdir()
    src_dll = _touch(tmp_path / "build" / BRIDGE_DLL_NAME, b"bridge-payload")

    result = install_bridge_plugin(game_dir, source_dll=src_dll)
    assert result.ok is False
    assert result.dest_path is None
    assert "BepInEx 6" in result.message
    assert "Unity.IL2CPP" in result.message


def test_install_bridge_plugin_missing_source_dll(tmp_path: Path, monkeypatch):
    game_dir = tmp_path / "game"
    (game_dir / "BepInEx").mkdir(parents=True)
    _touch(game_dir / "winhttp.dll")

    monkeypatch.setattr(bridge_installer, "find_bundled_bridge_dll", lambda: None)

    result = install_bridge_plugin(game_dir)
    assert result.ok is False
    assert result.dest_path is None
    assert BRIDGE_DLL_NAME in result.message

    missing_src = tmp_path / "nope" / BRIDGE_DLL_NAME
    result_explicit = install_bridge_plugin(game_dir, source_dll=missing_src)
    assert result_explicit.ok is False
    assert result_explicit.dest_path is None
    assert BRIDGE_DLL_NAME in result_explicit.message


def test_install_bridge_plugin_invalid_game_dir(tmp_path: Path):
    src_dll = _touch(tmp_path / "build" / BRIDGE_DLL_NAME, b"bridge-payload")
    invalid_dir = tmp_path / "missing_game_dir"

    result = install_bridge_plugin(invalid_dir, source_dll=src_dll)
    assert result.ok is False
    assert result.dest_path is None
    assert "does not exist" in result.message.lower()


def test_detect_game_dir_falls_back_to_common_candidates(tmp_path: Path, monkeypatch):
    fake_game = tmp_path / "SteamLibrary" / "Muv-Luv Girls Garden X"
    _touch(fake_game / GAME_EXE_NAME)

    monkeypatch.setattr(bridge_installer, "_detect_running_game_dir", lambda: None)
    monkeypatch.setattr(bridge_installer, "_common_game_dir_candidates", lambda: [tmp_path / "nope", fake_game])

    assert detect_game_dir() == fake_game

    monkeypatch.setattr(bridge_installer, "_common_game_dir_candidates", lambda: [tmp_path / "nope"])
    assert detect_game_dir() is None


def test_install_bridge_plugin_auto_installs_bepinex_from_zip(tmp_path: Path):
    import zipfile

    game_dir = tmp_path / "game"
    _touch(game_dir / GAME_EXE_NAME)
    src_dll = _touch(tmp_path / "build" / BRIDGE_DLL_NAME, b"bridge-v2")

    bep_zip = tmp_path / "BepInEx-Unity.IL2CPP-win-x64.zip"
    with zipfile.ZipFile(bep_zip, "w") as zf:
        zf.writestr("winhttp.dll", b"doorstop")
        zf.writestr("doorstop_config.ini", "[General]\nenabled=true\n")
        zf.writestr("BepInEx/core/BepInEx.Core.dll", b"core")

    result = bridge_installer.install_bridge_plugin(
        game_dir,
        source_dll=src_dll,
        auto_install_bepinex=True,
        bepinex_zip=bep_zip,
    )
    assert result.ok is True
    assert (game_dir / "winhttp.dll").is_file()
    assert (game_dir / "BepInEx" / "plugins" / BRIDGE_DLL_NAME).read_bytes() == b"bridge-v2"


def test_install_bepinex_rejects_zip_slip(tmp_path: Path):
    import zipfile

    game_dir = tmp_path / "game"
    game_dir.mkdir()
    bad_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../escape.txt", b"nope")

    result = bridge_installer.install_bepinex(game_dir, archive_path=bad_zip)
    assert result.ok is False
    assert "unsafe zip entry" in result.message.lower()
    assert not (tmp_path / "escape.txt").exists()


def test_uninstall_bridge_plugin_only_and_with_bepinex(tmp_path: Path):
    game_dir = tmp_path / "game"
    _touch(game_dir / "winhttp.dll", b"doorstop")
    _touch(game_dir / "doorstop_config.ini", b"cfg")
    _touch(game_dir / "BepInEx" / "plugins" / BRIDGE_DLL_NAME, b"bridge")

    res_plugin = bridge_installer.uninstall_bridge_plugin(game_dir, remove_bepinex=False)
    assert res_plugin.ok is True
    assert not (game_dir / "BepInEx" / "plugins" / BRIDGE_DLL_NAME).exists()
    assert (game_dir / "winhttp.dll").is_file()

    res_all = bridge_installer.uninstall_bridge_plugin(game_dir, remove_bepinex=True)
    assert res_all.ok is True
    assert not (game_dir / "winhttp.dll").exists()
    assert not (game_dir / "doorstop_config.ini").exists()
    assert not (game_dir / "BepInEx").exists()
