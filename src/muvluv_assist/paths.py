"""Runtime path resolution helpers supporting both source and PyInstaller-frozen runs."""

from __future__ import annotations

from pathlib import Path
import sys


def is_frozen() -> bool:
    """Return True when running inside a frozen executable bundle (e.g. PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """Return the directory where user-editable files (`config.yaml`, `logs/`) live."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def bundle_root() -> Path | None:
    """Return PyInstaller's `_MEIPASS` extraction directory when frozen, else `None`."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass).resolve()
    return None


def default_config_path() -> Path:
    """Return the default `config.yaml` path (next to `.exe` when frozen, else `./config.yaml`)."""
    if is_frozen():
        return app_root() / "config.yaml"
    return Path("config.yaml")


def default_log_dir() -> Path:
    """Return the default `logs` directory (next to `.exe` when frozen, else `./logs`)."""
    if is_frozen():
        return app_root() / "logs"
    return Path("logs")


def find_resource(
    rel_path: str | Path,
    *,
    anchor_file: str | Path | None = None,
) -> Path | None:
    """Locate a bundled or workspace resource file across frozen and source layouts."""
    rel = Path(rel_path)
    candidates: list[Path] = []
    if is_frozen():
        candidates.append(app_root())
    meipass = bundle_root()
    if meipass is not None:
        candidates.append(meipass)
    candidates.append(Path.cwd())
    if anchor_file is not None:
        candidates.extend(Path(anchor_file).resolve().parents)

    seen: set[Path] = set()
    for base in candidates:
        if base in seen:
            continue
        seen.add(base)
        target = base / rel
        if target.is_file():
            return target
    return None
