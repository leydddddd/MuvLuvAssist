"""Unit tests for frozen/source runtime path helpers."""

from __future__ import annotations

from pathlib import Path
import sys

from muvluv_assist import paths


def test_unfrozen_defaults(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.chdir(tmp_path)

    assert paths.is_frozen() is False
    assert paths.bundle_root() is None
    assert paths.app_root() == tmp_path
    assert paths.default_config_path() == Path("config.yaml")
    assert paths.default_log_dir() == Path("logs")


def test_frozen_defaults_and_find_resource(monkeypatch, tmp_path: Path) -> None:
    exe_dir = tmp_path / "dist" / "MuvLuvAssist"
    exe_dir.mkdir(parents=True)
    exe_path = exe_dir / "MuvLuvAssist.exe"
    exe_path.write_text("", encoding="utf-8")

    meipass_dir = exe_dir / "_internal"
    (meipass_dir / "scripts").mkdir(parents=True)
    rdp_script = meipass_dir / "scripts" / "setup_local_rdp.ps1"
    rdp_script.write_text("# rdp", encoding="utf-8")

    mascot = exe_dir / "mascot.png"
    mascot.write_bytes(b"png")

    other_cwd = tmp_path / "somewhere_else"
    other_cwd.mkdir()
    monkeypatch.chdir(other_cwd)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_path))
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass_dir), raising=False)

    assert paths.is_frozen() is True
    assert paths.app_root() == exe_dir.resolve()
    assert paths.bundle_root() == meipass_dir.resolve()
    assert paths.default_config_path() == exe_dir.resolve() / "config.yaml"
    assert paths.default_log_dir() == exe_dir.resolve() / "logs"

    assert paths.find_resource("mascot.png") == mascot.resolve()
    assert paths.find_resource(Path("scripts") / "setup_local_rdp.ps1") == rdp_script.resolve()
    assert paths.find_resource("does_not_exist.txt") is None
