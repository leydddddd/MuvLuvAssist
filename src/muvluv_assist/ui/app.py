"""PySide6 desktop UI matching the Muv-LuvAssist v1.0 mockup and wired to MazeRunner."""

from __future__ import annotations

import argparse
import base64
from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import re
import subprocess
import sys
import threading

from PySide6.QtCore import QPoint, Qt, QThread, Signal
from PySide6.QtGui import QIntValidator, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from muvluv_assist import __version__
from muvluv_assist.activities.runner import ExtracurricularRunner
from muvluv_assist.bridge_installer import (
    detect_game_dir,
    inspect_bepinex_status,
    install_bridge_plugin,
    uninstall_bridge_plugin,
)
from muvluv_assist.config import (
    VALID_EXERCISE_DIFFICULTIES,
    AppConfig,
    TuneUpRule,
    load_config,
    save_config,
)
from muvluv_assist.daily.runner import DailyRoutineRunner
from muvluv_assist.exercises.runner import ExercisesRunner
from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.maze.runner import MazeRunner, make_win32_hotkey_checker, resolve_hotkey_vk
from muvluv_assist.maze.tuneup_tracker import TuneUpTracker
from muvluv_assist.paths import default_config_path, default_log_dir, find_resource
from muvluv_assist.simulation.runner import SimulationRunner
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.win32.input import (
    MAX_TIME_SCALE,
    MIN_TIME_SCALE,
    DirectBridgeInputController,
    DryRunInputController,
    FgFlashInputController,
    StealthFollowInputController,
)
from muvluv_assist.win32.window import GameWindowController

_NAV_TABS: tuple[str, ...] = (
    "Main",
    "Main Quest",
    "Maze Dive",
    "Simulation",
    "Exercises",
    "Event",
    "Team Solver",
    "Setting",
)

_TAB_START_LABELS: dict[str, str] = {
    "Main": "Start Daily Routine",
    "Maze Dive": "Start Maze Dive",
    "Simulation": "Start Simulation",
    "Exercises": "Start Exercises",
}

_TAB_WORKER_MODES: dict[str, str] = {
    "Main": "daily",
    "Maze Dive": "maze",
    "Simulation": "simulation",
    "Exercises": "exercises",
}

_EXERCISE_DIFFICULTY_LABELS: dict[str, str] = {
    "highest": "Highest Available",
    "normal": "Normal",
    "hard": "Hard",
    "expert": "Expert",
    "legend": "Legend",
    "endless": "Endless",
}

_ROUTE_LABELS: dict[str, str] = {
    "BATTLE": "Battle",
    "RISKY_BATTLE": "Risky Battle",
    "SHOP": "Shop",
    "REST": "Rest",
    "EVENT": "Event",
    "SUPPORT": "Support",
    "BOSS_BATTLE": "Boss Battle",
}
_ROUTE_KEYS: dict[str, str] = {label: key for key, label in _ROUTE_LABELS.items()}
_ALL_RELICS: tuple[str, ...] = (
    "Double Strike",
    "Explosion",
    "Boost Gear",
    "Reflect",
    "Vital Core",
    "Life Core",
)

_TUNEUP_TABS: tuple[str, ...] = ("Daily", "Type Gear", "Mining", "Artifacts")
_SUBTABS_BY_TAB: dict[str, tuple[str, ...]] = {
    "Daily": ("Skill Report I", "Skill Report II", "Disk", "Unit"),
    "Type Gear": ("Physical", "EN", "Agile"),
    "Mining": (),
    "Artifacts": ("Physical", "EN", "Agile"),
}
_TUNEUP_ITEMS_BY_TAB_SUBTAB: dict[tuple[str, str], tuple[str, ...]] = {
    ("Daily", "Skill Report I"): (
        "Aggressive Skill Report I",
        "Smart Skill Report I",
        "Shy Skill Report I",
        "Cute Skill Report I",
        "Comical Skill Report I",
        "Clever Skill Report I",
    ),
    ("Daily", "Skill Report II"): (
        "Aggressive Skill Report II",
        "Smart Skill Report II",
        "Shy Skill Report II",
        "Cute Skill Report II",
        "Comical Skill Report II",
        "Clever Skill Report II",
    ),
    ("Daily", "Disk"): ("Disk",),
    ("Daily", "Unit"): ("Unit",),
    ("Type Gear", "Physical"): (
        "Phys. Type Sensor",
        "Phys. Type Actuator",
        "Phys. Type Battery",
        "Phys. Type Jet Engine",
    ),
    ("Type Gear", "EN"): (
        "EN Type Sensor",
        "EN Type Actuator",
        "EN Type Battery",
        "EN Type Jet Engine",
    ),
    ("Type Gear", "Agile"): (
        "Agile Type Sensor",
        "Agile Type Actuator",
        "Agile Type Battery",
        "Agile Type Jet Engine",
    ),
    ("Mining", ""): (
        "Mining Rate (Funds)",
        "Mining Rate (Training Report)",
        "Mining Rate (Technical Report)",
    ),
    ("Artifacts", "Physical"): (
        "Artifact - HP",
        "Artifact - ATK",
        "Artifact - DEF",
        "Artifact - AS",
        "Artifact - CRT",
    ),
    ("Artifacts", "EN"): (
        "Artifact - HP",
        "Artifact - ATK",
        "Artifact - DEF",
        "Artifact - AS",
        "Artifact - CRT",
    ),
    ("Artifacts", "Agile"): (
        "Artifact - HP",
        "Artifact - ATK",
        "Artifact - DEF",
        "Artifact - AS",
        "Artifact - CRT",
    ),
}
_DEFAULT_SUBTAB_BY_ITEM: dict[str, str] = {
    "Aggressive Skill Report I": "Skill Report I",
    "Smart Skill Report I": "Skill Report I",
    "Shy Skill Report I": "Skill Report I",
    "Cute Skill Report I": "Skill Report I",
    "Comical Skill Report I": "Skill Report I",
    "Clever Skill Report I": "Skill Report I",
    "Aggressive Skill Report II": "Skill Report II",
    "Disk": "Disk",
    "Unit": "Unit",
    "Phys. Type Sensor": "Physical",
    "Phys. Type Actuator": "Physical",
    "Phys. Type Battery": "Physical",
    "Phys. Type Jet Engine": "Physical",
    "EN Type Sensor": "EN",
    "EN Type Actuator": "EN",
    "EN Type Battery": "EN",
    "EN Type Jet Engine": "EN",
    "Agile Type Sensor": "Agile",
    "Agile Type Actuator": "Agile",
    "Agile Type Battery": "Agile",
    "Agile Type Jet Engine": "Agile",
    "Artifact - HP": "Physical",
    "Artifact - ATK": "Physical",
    "Artifact - DEF": "Physical",
    "Artifact - AS": "Physical",
    "Artifact - CRT": "Physical",
}

def _resolve_ui_dir() -> Path:
    """Resolve the UI asset directory (works in both source and PyInstaller frozen builds)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled = Path(meipass) / "muvluv_assist" / "ui"
            if bundled.is_dir():
                return bundled
    return Path(__file__).resolve().parent


_UI_DIR = _resolve_ui_dir()
_CHEVRON_SVG = (_UI_DIR / "chevron_down.svg").as_posix()
_CHEVRON_UP_SVG = (_UI_DIR / "chevron_up.svg").as_posix()
_CHECK_SVG = (_UI_DIR / "check.svg").as_posix()

_APP_QSS = f"""
QWidget#RootWidget {{
    background: transparent;
    color: #162433;
    font-family: "Bahnschrift", "Segoe UI", sans-serif;
    font-size: 12px;
}}
QFrame#GlassContainer {{
    background-color: rgba(216, 236, 252, 242);
    border: 1px solid rgba(110, 172, 224, 210);
    border-radius: 14px;
}}
QFrame#HeaderBar {{
    background-color: rgba(232, 245, 255, 230);
    border: 1px solid rgba(140, 194, 235, 165);
    border-radius: 10px;
}}
QFrame#NavPanel, QFrame#CenterPanel, QFrame#LogPanel {{
    background-color: rgba(228, 243, 254, 222);
    border: 1px solid rgba(136, 190, 232, 165);
    border-radius: 10px;
}}
QPushButton#NavButton {{
    background-color: rgba(208, 227, 244, 180);
    border: 1px solid rgba(145, 192, 228, 150);
    border-radius: 8px;
    padding: 8px 12px;
    text-align: left;
    color: #3b5066;
    font-size: 12.5px;
    font-weight: 500;
}}
QPushButton#NavButton:hover {{
    background-color: rgba(192, 221, 244, 210);
    color: #132538;
}}
QPushButton#NavButton:checked {{
    background-color: rgba(196, 233, 248, 235);
    border: 1px solid rgba(6, 182, 212, 175);
    border-left: 5px solid #06b6d4;
    color: #0e2438;
    font-weight: 600;
}}
QGroupBox {{
    background-color: rgba(238, 248, 255, 215);
    border: 1px solid rgba(132, 188, 232, 160);
    border-radius: 10px;
    margin-top: 12px;
    padding: 12px 12px 10px 12px;
    font-weight: 600;
    color: #152b40;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: #0e7490;
}}
QCheckBox, QRadioButton {{
    spacing: 8px;
    color: #182b3d;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid #67b6d6;
    background-color: #eef9fc;
}}
QCheckBox::indicator {{
    border-radius: 4px;
}}
QRadioButton::indicator {{
    border-radius: 8px;
}}
QCheckBox::indicator:checked {{
    background-color: #06b6d4;
    border: 1px solid #0891b2;
    image: url("{_CHECK_SVG}");
}}
QRadioButton::indicator:checked {{
    background-color: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 #06b6d4, stop:0.52 #06b6d4, stop:0.58 #eef9fc, stop:1 #eef9fc);
    border: 1px solid #06b6d4;
    border-radius: 8px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: #eaf7fb;
    border: 1px solid #9fd0e6;
    border-radius: 7px;
    padding: 5px 10px;
    color: #15283a;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid #06b6d4;
}}
QSpinBox, QDoubleSpinBox {{
    padding: 5px 24px 5px 10px;
}}
QSpinBox QLineEdit, QDoubleSpinBox QLineEdit {{
    border: none;
    background: transparent;
    padding: 0 0 0 6px;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    width: 18px;
    border-left: 1px solid rgba(120, 184, 224, 130);
    background-color: rgba(6, 182, 212, 22);
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url("{_CHEVRON_UP_SVG}");
    width: 8px;
    height: 8px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url("{_CHEVRON_SVG}");
    width: 8px;
    height: 8px;
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: rgba(6, 182, 212, 55);
}}
QScrollArea, QWidget#ScrollContent {{
    background: transparent;
    border: none;
}}
QPushButton#TuneUpTabBtn {{
    text-align: center;
    padding: 6px 14px;
    border-radius: 8px;
    background-color: rgba(255, 255, 255, 165);
    border: 1px solid rgba(135, 195, 226, 150);
    color: #24394c;
    font-weight: 500;
}}
QPushButton#TuneUpTabBtn:hover {{
    background-color: rgba(235, 250, 255, 220);
}}
QPushButton#TuneUpTabBtn:checked {{
    background-color: rgba(6, 182, 212, 34);
    border: 1px solid #06b6d4;
    border-bottom: 3px solid #06b6d4;
    color: #0b2236;
    font-weight: 700;
}}
QPushButton#NavPlaceholderBtn {{
    text-align: left;
    padding: 9px 14px;
    border-radius: 9px;
    background-color: rgba(255, 255, 255, 110);
    border: 1px solid rgba(135, 195, 226, 95);
    color: #5b7285;
    font-weight: 500;
}}
QPushButton#NavPlaceholderBtn:hover {{
    background-color: rgba(235, 250, 255, 160);
}}
QPushButton#NavPlaceholderBtn:checked {{
    background-color: rgba(210, 242, 252, 210);
    border-left: 4px solid #67c5dc;
    color: #2c4356;
}}
QComboBox {{
    padding-right: 28px;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid rgba(120, 184, 224, 130);
    border-top-right-radius: 7px;
    border-bottom-right-radius: 7px;
    background-color: rgba(6, 182, 212, 22);
}}
QComboBox::down-arrow {{
    image: url("{_CHEVRON_SVG}");
    width: 12px;
    height: 12px;
}}
QComboBox QAbstractItemView {{
    background-color: #eef8fd;
    border: 1px solid #7fc3e2;
    border-radius: 6px;
    selection-background-color: #bce8f7;
    selection-color: #0e2438;
}}
QListWidget {{
    background-color: #eaf7fb;
    border: 1px solid #9fd0e6;
    border-radius: 8px;
    padding: 4px;
}}
QListWidget::item {{
    padding: 3px 4px;
    border-radius: 4px;
}}
QListWidget::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid #67b6d6;
    border-radius: 4px;
    background-color: #eef9fc;
}}
QListWidget::indicator:checked {{
    background-color: #06b6d4;
    border: 1px solid #0891b2;
    image: url("{_CHECK_SVG}");
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 0 4px 0;
}}
QScrollBar::handle:vertical {{
    background: rgba(6, 182, 212, 110);
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(6, 182, 212, 180);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QPlainTextEdit#LogText {{
    background-color: rgba(237, 248, 255, 185);
    border: 1px solid rgba(136, 190, 232, 175);
    border-radius: 8px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 10.5px;
    color: #142738;
}}
QLabel#LogHeader {{
    background-color: rgba(196, 228, 248, 220);
    border: 1px solid rgba(110, 178, 224, 170);
    border-radius: 7px;
    padding: 5px;
    font-weight: 600;
    color: #0e4a66;
}}
QLabel#PanelStatus {{
    background-color: rgba(235, 249, 255, 215);
    border: 1px solid rgba(120, 188, 228, 170);
    border-radius: 7px;
    padding: 6px 8px;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    color: #0e4a66;
}}
QPushButton#ActionPrimary {{
    background-color: #06b6d4;
    border: 1px solid #0891b2;
    border-radius: 7px;
    padding: 7px 12px;
    font-weight: 600;
    color: #ffffff;
}}
QPushButton#ActionPrimary:hover {{
    background-color: #0891b2;
}}
QPushButton#ActionPrimary:disabled {{
    background-color: #9ed8e6;
    border-color: #8cc4d2;
}}
QPushButton#ActionSecondary {{
    background-color: rgba(230, 245, 250, 230);
    border: 1px solid #96cbe0;
    border-radius: 7px;
    padding: 6px 10px;
    color: #163246;
}}
QPushButton#ActionSecondary:hover {{
    background-color: #d5eef7;
}}
QPushButton#ActionDanger {{
    background-color: rgba(254, 226, 226, 235);
    border: 1px solid #fca5a5;
    border-radius: 7px;
    padding: 7px 12px;
    font-weight: 600;
    color: #881337;
}}
QPushButton#ActionDanger:hover {{
    background-color: #fecaca;
}}
QPushButton#WindowCtrlBtn {{
    background-color: rgba(255, 255, 255, 130);
    border: 1px solid rgba(120, 184, 224, 150);
    border-radius: 7px;
    color: #1e3a52;
    font-family: "Segoe UI", sans-serif;
    font-weight: 600;
    font-size: 14px;
    padding-bottom: 2px;
}}
QPushButton#WindowCtrlBtn:hover {{
    background-color: rgba(6, 182, 212, 55);
    border-color: #06b6d4;
}}
"""


def _find_mascot_path() -> Path | None:
    return find_resource("mascot.png", anchor_file=__file__)


def _find_rdp_script_path() -> Path | None:
    return find_resource(Path("scripts") / "setup_local_rdp.ps1", anchor_file=__file__)


class _DraggableHeaderBar(QFrame):
    """Custom frameless title bar supporting click-and-drag window movement."""

    def __init__(self, window: QMainWindow) -> None:
        super().__init__(window)
        self._window = window
        self._drag_offset: QPoint | None = None

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._drag_offset = None
        super().mouseReleaseEvent(event)


def _infer_sub_tab(tab: str, item: str, explicit_sub_tab: str | None = None) -> str | None:
    if explicit_sub_tab:
        return explicit_sub_tab
    if tab == "Mining":
        return None
    return _DEFAULT_SUBTAB_BY_ITEM.get(item)


class PriorityListEditor(QWidget):
    """Checkable, reorderable priority list with Up/Down buttons."""

    def __init__(self, items: list[tuple[str, bool]], parent: QWidget | None = None, *, removable: bool = False) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.list_widget = QListWidget(self)
        self.list_widget.setMinimumHeight(110)
        self.set_items(items)
        layout.addWidget(self.list_widget, 1)

        btn_col = QVBoxLayout()
        btn_col.setSpacing(4)
        self.up_btn = QPushButton("▲", self)
        self.up_btn.setObjectName("ActionSecondary")
        self.up_btn.setFixedWidth(34)
        self.up_btn.clicked.connect(lambda: self._move_selected(-1))

        self.down_btn = QPushButton("▼", self)
        self.down_btn.setObjectName("ActionSecondary")
        self.down_btn.setFixedWidth(34)
        self.down_btn.clicked.connect(lambda: self._move_selected(1))

        btn_col.addWidget(self.up_btn)
        btn_col.addWidget(self.down_btn)
        if removable:
            self.remove_btn = QPushButton("×", self)
            self.remove_btn.setObjectName("ActionSecondary")
            self.remove_btn.setFixedWidth(34)
            self.remove_btn.clicked.connect(self._remove_selected)
            btn_col.addWidget(self.remove_btn)
        btn_col.addStretch(1)
        layout.addLayout(btn_col)

    def set_items(
        self,
        items: list[tuple[str, bool]],
        tooltips: dict[str, str] | None = None,
    ) -> None:
        self.list_widget.clear()
        for label, checked in items:
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            if tooltips and label in tooltips:
                item.setToolTip(tooltips[label])
            self.list_widget.addItem(item)

    def checked_labels(self) -> list[str]:
        out: list[str] = []
        for idx in range(self.list_widget.count()):
            item = self.list_widget.item(idx)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                out.append(item.text())
        return out

    def _move_selected(self, delta: int) -> None:
        row = self.list_widget.currentRow()
        if row < 0:
            return
        target = row + delta
        if target < 0 or target >= self.list_widget.count():
            return
        item = self.list_widget.takeItem(row)
        self.list_widget.insertItem(target, item)
        self.list_widget.setCurrentRow(target)

    def _remove_selected(self) -> None:
        row = self.list_widget.currentRow()
        if row >= 0:
            self.list_widget.takeItem(row)

    def add_item(self, label: str, checked: bool = True, tooltip: str = "") -> bool:
        for idx in range(self.list_widget.count()):
            existing = self.list_widget.item(idx)
            if existing is not None and existing.text() == label:
                return False
        item = QListWidgetItem(label)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        if tooltip:
            item.setToolTip(tooltip)
        self.list_widget.addItem(item)
        return True


class _NoWheelComboBox(QComboBox):
    """QComboBox that passes wheel scrolling to the parent scroll area when closed."""

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self.view().isVisible():
            super().wheelEvent(event)
            return
        event.ignore()


class MazeWorker(QThread):
    """Background worker executing `MazeRunner` while streaming logs and status to Qt."""

    log_line = Signal(str)
    panel_updated = Signal(str)
    run_finished = Signal(int)
    run_failed = Signal(str)

    def __init__(
        self,
        cfg: AppConfig,
        log_dir: Path,
        verbose: bool = False,
        runner_fn: Callable[[AppConfig, AssistLogger, Callable[[int], bool]], int] | None = None,
        parent: QWidget | None = None,
        mode: str = "maze",
    ) -> None:
        super().__init__(parent)
        self.cfg = deepcopy(cfg)
        self.log_dir = Path(log_dir)
        self.verbose = verbose
        self._runner_fn = runner_fn
        self.mode = mode
        self._lock = threading.Lock()
        self._pause_pulses = 0
        self._stop_pulses = 0
        self._active_daily_runner: DailyRoutineRunner | None = None
        self._pause_vk = resolve_hotkey_vk(self.cfg.runner.pause_hotkey)
        self._stop_vk = resolve_hotkey_vk(self.cfg.runner.stop_hotkey)

    def request_pause_toggle(self) -> None:
        with self._lock:
            self._pause_pulses += 1

    def request_stop(self) -> None:
        with self._lock:
            self._stop_pulses += 1
            daily_runner = self._active_daily_runner
        if daily_runner is not None:
            daily_runner.request_stop()

    def _make_combined_hotkey_checker(self) -> Callable[[int], bool]:
        win32_checker = make_win32_hotkey_checker()

        def _checker(vk: int) -> bool:
            with self._lock:
                if vk == self._stop_vk and self._stop_pulses > 0:
                    self._stop_pulses -= 1
                    return True
                if vk == self._pause_vk and self._pause_pulses > 0:
                    self._pause_pulses -= 1
                    return True
            return win32_checker(vk)

        return _checker

    def run(self) -> None:
        logger = AssistLogger(
            self.log_dir,
            verbose=self.verbose,
            on_status=lambda msg: self.log_line.emit(f"[INFO] {msg}"),
            on_debug=(lambda msg: self.log_line.emit(f"[DEBUG] {msg}")) if self.verbose else None,
            on_panel=self.panel_updated.emit,
        )
        bridge_ctrl: DirectBridgeInputController | None = None
        try:
            hotkey_checker = self._make_combined_hotkey_checker()
            if self._runner_fn is not None:
                code = self._runner_fn(self.cfg, logger, hotkey_checker)
                self.run_finished.emit(code)
                return

            window_ctrl = GameWindowController(self.cfg.window)
            ocr = OcrEngine()
            window_ctrl.wake_and_send_back()

            if self.cfg.window.dry_run:
                input_ctrl = DryRunInputController(
                    logger,
                    cooldown_sec=self.cfg.window.click_cooldown_sec,
                    canonical_size=self.cfg.window.canonical_size,
                )
                mode_label = "DRY-RUN"
            else:
                exec_mode = getattr(self.cfg.window, "execution_mode", "semi_background")
                if exec_mode == "direct_bridge":
                    bridge_ctrl = DirectBridgeInputController(
                        cooldown_sec=self.cfg.window.click_cooldown_sec,
                        mouse_down_ms=self.cfg.window.mouse_down_ms,
                        canonical_size=self.cfg.window.canonical_size,
                        bridge_url=self.cfg.window.bridge_url,
                        timeout_sec=self.cfg.window.bridge_timeout_sec,
                    )
                    input_ctrl = bridge_ctrl
                    try:
                        bridge_ctrl.apply_battle_config(
                            self.cfg.window.bypass_skip_lock,
                            self.cfg.window.battle_time_scale,
                        )
                    except Exception:
                        pass
                elif exec_mode == "semi_background_2":
                    input_ctrl = StealthFollowInputController(
                        cooldown_sec=self.cfg.window.click_cooldown_sec,
                        mouse_down_ms=self.cfg.window.mouse_down_ms,
                        canonical_size=self.cfg.window.canonical_size,
                        pre_click_settle_ms=self.cfg.window.pre_click_settle_ms,
                        post_click_settle_ms=self.cfg.window.post_click_settle_ms,
                        force_client_size=self.cfg.window.force_client_size,
                        idle_defer_ms=self.cfg.window.idle_defer_ms,
                        idle_max_wait_ms=self.cfg.window.idle_max_wait_ms,
                    )
                else:
                    input_ctrl = FgFlashInputController(
                        cooldown_sec=self.cfg.window.click_cooldown_sec,
                        mouse_down_ms=self.cfg.window.mouse_down_ms,
                        canonical_size=self.cfg.window.canonical_size,
                        pre_click_settle_ms=self.cfg.window.pre_click_settle_ms,
                        post_click_settle_ms=self.cfg.window.post_click_settle_ms,
                        cloak=(exec_mode != "foreground"),
                        idle_defer_ms=self.cfg.window.idle_defer_ms,
                        idle_max_wait_ms=self.cfg.window.idle_max_wait_ms,
                    )
                mode_label = "LIVE"

            max_steps = 1 if self.cfg.window.dry_run else None
            if self.mode == "daily":
                logger.status(
                    f"Starting Daily Routine ({mode_label}) | "
                    f"extra={self.cfg.daily.run_extracurricular} | "
                    f"idle={self.cfg.daily.run_idle_mining} | "
                    f"sim={self.cfg.daily.run_simulation} | "
                    f"exercises={self.cfg.daily.run_exercises} | "
                    f"maze={self.cfg.daily.run_maze_dive}"
                )
                daily_runner = DailyRoutineRunner(
                    self.cfg,
                    window_ctrl,
                    input_ctrl,
                    ocr,
                    logger,
                    hotkey_checker=hotkey_checker,
                )
                with self._lock:
                    self._active_daily_runner = daily_runner
                try:
                    daily_runner.run(max_steps_per_phase=max_steps)
                finally:
                    with self._lock:
                        self._active_daily_runner = None
            elif self.mode == "extracurricular":
                logger.status(
                    f"Starting Extracurricular & Idle Mining ({mode_label}) | "
                    f"collect_all={self.cfg.extracurricular.collect_all} | "
                    f"do_all={self.cfg.extracurricular.do_all} | "
                    f"idle_collect={self.cfg.extracurricular.idle_mining_collect}"
                )
                extra_runner = ExtracurricularRunner(
                    self.cfg,
                    window_ctrl,
                    input_ctrl,
                    ocr,
                    logger,
                    hotkey_checker=hotkey_checker,
                )
                extra_runner.run(max_steps=max_steps)
            elif self.mode == "exercises":
                logger.status(
                    f"Starting Exercises ({mode_label}) | "
                    f"difficulty={self.cfg.exercises.difficulty} | "
                    f"max_defeat_retries={self.cfg.exercises.max_defeat_retries} | "
                    f"auto_formation={self.cfg.exercises.auto_formation}"
                )
                ex_runner = ExercisesRunner(
                    self.cfg,
                    window_ctrl,
                    input_ctrl,
                    ocr,
                    logger,
                    hotkey_checker=hotkey_checker,
                )
                ex_runner.run(max_steps=max_steps)
            elif self.mode == "simulation":
                logger.status(
                    f"Starting Battle Simulation ({mode_label}) | "
                    f"tower={self.cfg.simulation.tower} | "
                    f"auto_run={self.cfg.simulation.auto_run} | "
                    f"max_defeat_retries={self.cfg.simulation.max_defeat_retries} | "
                    f"auto_formation={self.cfg.simulation.auto_formation}"
                )
                sim_runner = SimulationRunner(
                    self.cfg,
                    window_ctrl,
                    input_ctrl,
                    ocr,
                    logger,
                    hotkey_checker=hotkey_checker,
                )
                sim_runner.run(max_steps=max_steps)
            else:
                logger.status(
                    f"Starting Maze Dive Assistant ({mode_label}) | "
                    f"start_area={self.cfg.start_area.mode}:{self.cfg.start_area.target_area} | "
                    f"max_runs={self.cfg.runner.max_runs} | "
                    f"hotkeys={self.cfg.runner.pause_hotkey}/{self.cfg.runner.stop_hotkey}"
                )
                runner = MazeRunner(
                    self.cfg,
                    window_ctrl,
                    input_ctrl,
                    ocr,
                    logger,
                    hotkey_checker=hotkey_checker,
                )
                runner.run_loop(max_steps=max_steps)
            self.run_finished.emit(0)
        except Exception as exc:  # noqa: BLE001 - surface runtime failure to UI log
            logger.status(f"Worker stopped with error: {exc}")
            self.run_failed.emit(str(exc))
        finally:
            if bridge_ctrl is not None:
                try:
                    bridge_ctrl.apply_battle_config(self.cfg.window.bypass_skip_lock, 1.0)
                except Exception:
                    pass
            logger.close()


class MainWindow(QMainWindow):
    """Main desktop window implementing the Muv-LuvAssist v1.0 mockup."""

    rdp_log_signal = Signal(str)
    main_status_signal = Signal(str)

    def __init__(
        self,
        config_path: Path | None = None,
        *,
        log_dir: Path | None = None,
        verbose: bool = False,
        worker_factory: Callable[[AppConfig, Path, bool], MazeWorker] | None = None,
    ) -> None:
        super().__init__()
        self.config_path = config_path or default_config_path()
        self.log_dir = Path(log_dir) if log_dir is not None else default_log_dir()
        self.verbose = verbose
        self._worker_factory = worker_factory
        self._worker: MazeWorker | None = None
        self._status_refresh_thread: threading.Thread | None = None

        if self.config_path.is_file():
            self.cfg = load_config(self.config_path)
        else:
            self.cfg = AppConfig()

        self.setWindowTitle(f"Muv-LuvAssist v{__version__}")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(980, 560)
        self.resize(1180, 680)
        self.setStyleSheet(_APP_QSS)

        self._build_ui()
        self.rdp_log_signal.connect(self.append_log)
        self.main_status_signal.connect(self._on_main_status_updated)
        self.load_from_config(self.cfg)

    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)

        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(6, 6, 6, 6)

        self.glass_container = QFrame(root)
        self.glass_container.setObjectName("GlassContainer")
        root_layout.addWidget(self.glass_container)

        outer = QVBoxLayout(self.glass_container)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(10)

        outer.addWidget(self._build_header_bar())

        self._solver_db = None
        self._solver_db_error = ""
        try:
            from muvluv_assist.data.master_db import load_master_db

            self._solver_db = load_master_db(out_cache_path=self.log_dir / "master_cache" / "master_db.json")
        except Exception as exc:
            self._solver_db_error = str(exc)

        body = QHBoxLayout()
        body.setSpacing(10)
        body.addWidget(self._build_nav_panel())
        self.center_panel = self._build_center_panel()
        body.addWidget(self.center_panel, 1)
        self.log_panel = self._build_log_panel()
        body.addWidget(self.log_panel)
        outer.addLayout(body, 1)

        self.mascot_label: QLabel | None = None
        mascot_path = _find_mascot_path()
        if mascot_path is not None:
            pix = QPixmap(str(mascot_path))
            if not pix.isNull():
                lbl = QLabel(self.log_panel)
                lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                scaled = pix.scaledToHeight(
                    305, Qt.TransformationMode.SmoothTransformation
                )
                lbl.setPixmap(scaled)
                lbl.resize(scaled.size())
                lbl.lower()
                lbl.show()
                self.mascot_label = lbl
                self._position_mascot()

        self.size_grip = QSizeGrip(self.glass_container)
        self.size_grip.setFixedSize(16, 16)
        self.size_grip.setStyleSheet("background: transparent;")
        self._update_start_button_for_tab(self.stack.currentIndex())

    def _position_mascot(self) -> None:
        if hasattr(self, "size_grip"):
            self.size_grip.move(
                self.glass_container.width() - self.size_grip.width() - 4,
                self.glass_container.height() - self.size_grip.height() - 4,
            )
            self.size_grip.raise_()
        if self.mascot_label is None:
            return
        box = self.log_output.geometry()
        if box.width() > 0 and box.height() > 0:
            x = max(box.left() + 4, box.right() - self.mascot_label.width() - 6)
            y = max(box.top() + 4, box.bottom() - self.mascot_label.height() - 1)
        else:
            x = max(8, self.log_panel.width() - self.mascot_label.width() - 14)
            y = max(8, self.log_panel.height() - self.mascot_label.height() - 120)
        self.mascot_label.move(x, y)
        self.mascot_label.lower()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._position_mascot()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._position_mascot()

    def _build_header_bar(self) -> QFrame:
        bar = _DraggableHeaderBar(self)
        bar.setObjectName("HeaderBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 8, 10, 8)

        title = QLabel(f"▼   Muv-LuvAssist  |  v{__version__}", bar)
        title.setStyleSheet("font-weight: 600; font-size: 13.5px; color: #12324d;")
        layout.addWidget(title)
        layout.addStretch(1)

        min_btn = QPushButton("–", bar)
        min_btn.setObjectName("WindowCtrlBtn")
        min_btn.setFixedSize(28, 28)
        min_btn.clicked.connect(self.showMinimized)
        layout.addWidget(min_btn)

        close_btn = QPushButton("×", bar)
        close_btn.setObjectName("WindowCtrlBtn")
        close_btn.setFixedSize(28, 28)
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)
        return bar

    def _build_nav_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("NavPanel")
        panel.setFixedWidth(185)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(10)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}

        active_tabs = ("Main", "Maze Dive", "Simulation", "Exercises", "Team Solver")
        placeholder_tabs = ("Main Quest", "Event")

        for name in active_tabs:
            idx = _NAV_TABS.index(name)
            btn = QPushButton(name, panel)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            self.nav_group.addButton(btn, idx)
            self.nav_buttons[name] = btn
            layout.addWidget(btn)

        divider = QFrame(panel)
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: rgba(120, 184, 224, 120);")
        layout.addWidget(divider)

        for name in placeholder_tabs:
            idx = _NAV_TABS.index(name)
            btn = QPushButton(name, panel)
            btn.setObjectName("NavPlaceholderBtn")
            btn.setCheckable(True)
            self.nav_group.addButton(btn, idx)
            self.nav_buttons[name] = btn
            layout.addWidget(btn)

        layout.addStretch(1)

        setting_idx = _NAV_TABS.index("Setting")
        setting_btn = QPushButton("Setting", panel)
        setting_btn.setObjectName("NavButton")
        setting_btn.setCheckable(True)
        self.nav_group.addButton(setting_btn, setting_idx)
        self.nav_buttons["Setting"] = setting_btn
        layout.addWidget(setting_btn)

        self.nav_group.idClicked.connect(self._on_nav_clicked)
        return panel

    def _build_center_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("CenterPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)

        self.stack = QStackedWidget(panel)
        self.stack.addWidget(self._build_main_page())
        self.stack.addWidget(self._build_coming_soon_page())
        self.stack.addWidget(self._build_maze_dive_page())
        self.stack.addWidget(self._build_simulation_page())
        self.stack.addWidget(self._build_exercises_page())
        self.stack.addWidget(self._build_coming_soon_page())
        self.stack.addWidget(self._build_team_solver_page())
        self.stack.addWidget(self._build_setting_page())
        layout.addWidget(self.stack)

        maze_idx = _NAV_TABS.index("Maze Dive")
        self.nav_buttons["Maze Dive"].setChecked(True)
        self.stack.setCurrentIndex(maze_idx)
        return panel

    def _build_main_page(self) -> QWidget:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget(scroll)
        page.setObjectName("ScrollContent")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(6, 6, 8, 6)
        layout.setSpacing(10)

        extra_box = QGroupBox("Extracurricular && Idle Mining", page)
        extra_layout = QVBoxLayout(extra_box)
        self.extra_collect_all_check = QCheckBox(
            "Collect All Finished Extracurricular Assignments", extra_box
        )
        self.extra_do_all_check = QCheckBox(
            "Do All (Dispatch Unset Extracurricular Slots)", extra_box
        )
        self.extra_idle_collect_check = QCheckBox(
            "Idle Mining Collect", extra_box
        )
        gem_note = QLabel(
            "Gem Safety: Paid Volunteer refresh (100 gems) and Idle Time Saving (50 gems) "
            "remain disabled by default.",
            extra_box,
        )
        gem_note.setWordWrap(True)
        gem_note.setStyleSheet("font-weight: 400; font-size: 11.5px; color: #365066;")
        extra_layout.addWidget(self.extra_collect_all_check)
        extra_layout.addWidget(self.extra_do_all_check)
        extra_layout.addWidget(self.extra_idle_collect_check)
        extra_layout.addWidget(gem_note)
        layout.addWidget(extra_box)

        daily_box = QGroupBox("Daily Routine Sequencer", page)
        daily_layout = QVBoxLayout(daily_box)
        self.daily_run_extracurricular = QCheckBox(
            "1. Extracurricular Activities", daily_box
        )
        self.daily_run_idle = QCheckBox("2. Idle Mining Collect", daily_box)
        self.daily_run_sim = QCheckBox("3. Battle Simulation", daily_box)
        self.daily_run_exercises = QCheckBox("4. Exercises (Tactical)", daily_box)
        self.daily_run_maze = QCheckBox("5. Maze Dive", daily_box)
        daily_layout.addWidget(self.daily_run_extracurricular)
        daily_layout.addWidget(self.daily_run_idle)
        daily_layout.addWidget(self.daily_run_sim)
        daily_layout.addWidget(self.daily_run_exercises)
        daily_layout.addWidget(self.daily_run_maze)
        layout.addWidget(daily_box)

        status_box = QGroupBox("MemoryDB Daily Status", page)
        status_layout = QVBoxLayout(status_box)
        self.main_status_lbl = QLabel(
            "Click Refresh Status to query live MemoryDB telemetry (/state).",
            status_box,
        )
        self.main_status_lbl.setWordWrap(True)
        self.main_status_lbl.setStyleSheet("font-weight: 400; font-size: 11.5px; color: #163246;")
        self.refresh_main_status_btn = QPushButton("Refresh Status", status_box)
        self.refresh_main_status_btn.setObjectName("ActionSecondary")
        self.refresh_main_status_btn.clicked.connect(self._refresh_main_status)
        status_layout.addWidget(self.main_status_lbl)
        status_layout.addWidget(self.refresh_main_status_btn)
        layout.addWidget(status_box)

        rdp_box = QGroupBox("Background Session (Local RDP)", page)
        rdp_layout = QVBoxLayout(rdp_box)
        host_row = QHBoxLayout()
        host_row.addWidget(QLabel("Target Host:", rdp_box))
        self.rdp_host_input = QLineEdit("127.0.0.1", rdp_box)
        self.rdp_host_input.setPlaceholderText("127.0.0.1 or Hyper-V VM IP")
        host_row.addWidget(self.rdp_host_input, 1)
        rdp_layout.addLayout(host_row)

        self.rdp_launch_btn = QPushButton("Setup & Launch Local RDP", rdp_box)
        self.rdp_launch_btn.setObjectName("ActionSecondary")
        self.rdp_launch_btn.clicked.connect(self.launch_local_rdp)
        rdp_layout.addWidget(self.rdp_launch_btn)

        rdp_note = QLabel(
            "Triggers standard Windows UAC to enable RDP, create MuvLuvBot, "
            "and open mstsc. Use a Hyper-V VM / 2nd PC IP to keep this desktop unlocked.",
            rdp_box,
        )
        rdp_note.setWordWrap(True)
        rdp_note.setStyleSheet("font-weight: 400; font-size: 11.5px; color: #365066;")
        rdp_layout.addWidget(rdp_note)
        layout.addWidget(rdp_box)

        layout.addStretch(1)
        scroll.setWidget(page)
        return scroll

    @staticmethod
    def _format_main_status(state: dict | None) -> str:
        if not isinstance(state, dict):
            return "MemoryDB /state unavailable (ensure game + bridge plugin are running)."

        def _fmt(val: object, default: str = "?") -> str:
            return default if val is None else str(val)

        lines: list[str] = []
        if state.get("memory_db_ready") is False:
            lines.append("MemoryDB not ready (waiting for game initialization).")

        extra = state.get("extracurricular")
        if isinstance(extra, dict):
            lines.append(
                "Extracurricular: "
                f"done={_fmt(extra.get('done_count'))}, "
                f"doing={_fmt(extra.get('doing_count'))}, "
                f"unset={_fmt(extra.get('unset_count'))}"
            )
        else:
            lines.append("Extracurricular: unavailable")

        mining = state.get("mining")
        if isinstance(mining, dict):
            lines.append(
                f"Idle Mining: Lv.{_fmt(mining.get('current_level'))} | "
                f"Points: {_fmt(mining.get('point'))}"
            )
        else:
            lines.append("Idle Mining: unavailable")

        sim = state.get("simulation")
        if isinstance(sim, dict):
            towers = sim.get("towers")
            if isinstance(towers, dict) and towers:
                parts = []
                for tname, tinfo in towers.items():
                    if isinstance(tinfo, dict):
                        parts.append(f"{tname}:{_fmt(tinfo.get('attempts_left'))}")
                lines.append("Simulation: " + (", ".join(parts) if parts else "ready"))
            elif isinstance(sim.get("attempts_left"), dict):
                parts = [f"{k}:{_fmt(v)}" for k, v in sim["attempts_left"].items()]
                lines.append("Simulation: " + (", ".join(parts) if parts else "ready"))
            else:
                lines.append("Simulation: connected")
        else:
            lines.append("Simulation: unavailable")

        ex = state.get("exercises")
        if isinstance(ex, dict):
            att = _fmt(ex.get("attempts_left"))
            limit = _fmt(ex.get("daily_try_limit"))
            best = ex.get("best_damage")
            best_str = "-" if best is None else str(best)
            lines.append(f"Exercises: attempts={att}/{limit} | Best Damage: {best_str}")
        else:
            lines.append("Exercises: unavailable")

        return "\n".join(lines)

    def _refresh_main_status(self, _checked: bool = False) -> None:
        self.refresh_main_status_btn.setEnabled(False)
        self.main_status_lbl.setText("Refreshing MemoryDB status...")
        bridge_url = self.cfg.window.bridge_url
        timeout_sec = min(1.0, float(self.cfg.window.bridge_timeout_sec))

        def _fetch() -> None:
            state: dict | None = None
            try:
                ctrl = DirectBridgeInputController(
                    cooldown_sec=0.0,
                    bridge_url=bridge_url,
                    timeout_sec=timeout_sec,
                )
                raw = ctrl.get_state()
                if isinstance(raw, dict):
                    state = raw
            except Exception:
                state = None
            summary = self._format_main_status(state)
            try:
                self.main_status_signal.emit(summary)
            except RuntimeError:
                pass

        t = threading.Thread(target=_fetch, daemon=True)
        self._status_refresh_thread = t
        t.start()

    def _on_main_status_updated(self, summary: str) -> None:
        self.main_status_lbl.setText(summary)
        self.refresh_main_status_btn.setEnabled(True)

    def _build_exercises_page(self) -> QWidget:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget(scroll)
        content.setObjectName("ScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 6, 8, 6)
        layout.setSpacing(10)

        diff_box = QGroupBox("Difficulty", content)
        diff_layout = QHBoxLayout(diff_box)
        diff_layout.addWidget(QLabel("Target Difficulty:", diff_box))
        self.ex_difficulty_combo = _NoWheelComboBox(diff_box)
        for key in VALID_EXERCISE_DIFFICULTIES:
            self.ex_difficulty_combo.addItem(
                _EXERCISE_DIFFICULTY_LABELS.get(key, key.title()), userData=key
            )
        diff_layout.addWidget(self.ex_difficulty_combo, 1)
        layout.addWidget(diff_box)

        run_box = QGroupBox("Run && Defeat Policy", content)
        run_layout = QVBoxLayout(run_box)
        self.ex_auto_skip_check = QCheckBox("Auto Skip Combat", run_box)
        self.ex_stop_zero_attempts_check = QCheckBox(
            "Stop cleanly when 0 daily attempts remain", run_box
        )
        defeat_row = QHBoxLayout()
        defeat_row.addWidget(QLabel("Max Defeat Retries (0 = stop on 1st defeat):", run_box))
        self.ex_max_defeat_spin = QSpinBox(run_box)
        self.ex_max_defeat_spin.setRange(0, 20)
        self.ex_max_defeat_spin.setFixedWidth(80)
        defeat_row.addWidget(self.ex_max_defeat_spin)
        defeat_row.addStretch(1)
        run_layout.addWidget(self.ex_auto_skip_check)
        run_layout.addWidget(self.ex_stop_zero_attempts_check)
        run_layout.addLayout(defeat_row)
        layout.addWidget(run_box)

        form_box = QGroupBox("Auto Formation", content)
        form_layout = QVBoxLayout(form_box)
        form_row = QHBoxLayout()
        form_row.addWidget(QLabel("Before Deploy:", form_box))
        self.ex_auto_form_combo = _NoWheelComboBox(form_box)
        for label, key in (
            ("None (Keep Current)", "none"),
            ("Attack", "attack"),
            ("Defense", "defense"),
            ("Balance", "balance"),
        ):
            self.ex_auto_form_combo.addItem(label, userData=key)
        form_row.addWidget(self.ex_auto_form_combo, 1)
        form_layout.addLayout(form_row)
        self.ex_equip_memory_check = QCheckBox(
            "Equip a Memory to each student (on Auto)", form_box
        )
        form_layout.addWidget(self.ex_equip_memory_check)
        layout.addWidget(form_box)

        note = QLabel(
            "Note: Select this tab and press Start to run SchoolTacticalExercise "
            "(uses Direct Bridge / OCR and Dry Run settings).",
            content,
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #365066; font-style: italic;")
        layout.addWidget(note)
        layout.addStretch(1)

        scroll.setWidget(content)
        return scroll

    def _build_simulation_page(self) -> QWidget:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget(scroll)
        content.setObjectName("ScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 6, 8, 6)
        layout.setSpacing(10)

        tower_box = QGroupBox("Tower Selector", content)
        tower_layout = QHBoxLayout(tower_box)
        tower_layout.addWidget(QLabel("Target Tower:", tower_box))
        self.sim_tower_combo = _NoWheelComboBox(tower_box)
        for label, key in (
            ("All Attributes", "all_attributes"),
            ("Aggressive", "aggressive"),
            ("Smart", "smart"),
            ("Shy", "shy"),
            ("Cute", "cute"),
            ("Daily Towers -> All Attributes", "daily_then_all"),
        ):
            self.sim_tower_combo.addItem(label, userData=key)
        tower_layout.addWidget(self.sim_tower_combo, 1)
        layout.addWidget(tower_box)

        run_box = QGroupBox("Run && Defeat Policy", content)
        run_layout = QVBoxLayout(run_box)
        self.sim_auto_run_check = QCheckBox(
            "Auto Run (advance stages continuously)", run_box
        )
        self.sim_auto_skip_check = QCheckBox(
            "Auto Skip Combat", run_box
        )
        self.sim_stop_zero_attempts_check = QCheckBox(
            "Stop cleanly when 0 daily attempts remain", run_box
        )
        defeat_row = QHBoxLayout()
        defeat_row.addWidget(QLabel("Max Defeat Retries (0 = stop on 1st defeat):", run_box))
        self.sim_max_defeat_spin = QSpinBox(run_box)
        self.sim_max_defeat_spin.setRange(0, 20)
        self.sim_max_defeat_spin.setFixedWidth(80)
        defeat_row.addWidget(self.sim_max_defeat_spin)
        defeat_row.addStretch(1)
        run_layout.addWidget(self.sim_auto_run_check)
        run_layout.addWidget(self.sim_auto_skip_check)
        run_layout.addWidget(self.sim_stop_zero_attempts_check)
        run_layout.addLayout(defeat_row)
        layout.addWidget(run_box)

        form_box = QGroupBox("Auto Formation", content)
        form_layout = QVBoxLayout(form_box)
        form_row = QHBoxLayout()
        form_row.addWidget(QLabel("Before Deploy:", form_box))
        self.sim_auto_form_combo = _NoWheelComboBox(form_box)
        for label, key in (
            ("None (Keep Current)", "none"),
            ("Attack", "attack"),
            ("Defense", "defense"),
            ("Balance", "balance"),
        ):
            self.sim_auto_form_combo.addItem(label, userData=key)
        form_row.addWidget(self.sim_auto_form_combo, 1)
        form_layout.addLayout(form_row)
        self.sim_equip_memory_check = QCheckBox(
            "Equip a Memory to each student (on Auto)", form_box
        )
        form_layout.addWidget(self.sim_equip_memory_check)
        layout.addWidget(form_box)

        note = QLabel(
            "Note: Select this tab and press Start to run Battle Simulation "
            "(uses Combat Auto Skip and Dry Run settings).",
            content,
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #365066; font-style: italic;")
        layout.addWidget(note)
        layout.addStretch(1)

        scroll.setWidget(content)
        return scroll

    def launch_local_rdp(self) -> None:
        script_path = _find_rdp_script_path()
        if script_path is None:
            QMessageBox.warning(
                self,
                "RDP Script Not Found",
                "Could not locate scripts/setup_local_rdp.ps1.",
            )
            return
        host = self.rdp_host_input.text().strip() or "127.0.0.1"
        rdp_log = (self.log_dir / "rdp_setup.log").resolve()
        rdp_log.parent.mkdir(parents=True, exist_ok=True)
        if rdp_log.exists():
            rdp_log.unlink()

        def _ps_quote(value: str) -> str:
            return "'" + value.replace("'", "''") + "'"

        inner_ps = (
            f"& {_ps_quote(str(script_path.resolve()))} "
            f"-TargetHost {_ps_quote(host)} "
            f"-LogPath {_ps_quote(str(rdp_log))} "
            f"-EnableLocalRdp -CreateUser -Launch"
        )
        encoded = base64.b64encode(inner_ps.encode("utf-16le")).decode("ascii")
        outer_cmd = (
            "Start-Process powershell -Verb RunAs -Wait "
            f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{encoded}'"
        )
        self.append_log(f"[INFO] [RDP] Requesting UAC elevation for host={host} (log: {rdp_log})")
        try:
            proc = subprocess.Popen(["powershell", "-NoProfile", "-Command", outer_cmd])
            # Poll rdp_setup.log in a lightweight daemon thread if this is a real Popen object.
            if hasattr(proc, "wait"):
                def _watch() -> None:
                    proc.wait()
                    if rdp_log.is_file():
                        for line in rdp_log.read_text(encoding="utf-8", errors="replace").splitlines():
                            if line.startswith("[RDP"):
                                self.rdp_log_signal.emit(line)
                    else:
                        self.rdp_log_signal.emit(
                            "[INFO] [RDP] Elevated window closed without log (UAC cancelled or closed)."
                        )

                threading.Thread(target=_watch, daemon=True).start()
        except OSError as exc:
            QMessageBox.warning(self, "Local RDP Launch Failed", str(exc))

    def _build_coming_soon_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        lbl = QLabel("Coming Soon....", page)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("font-style: italic; font-size: 16px; color: #3d4d5e;")
        layout.addWidget(lbl)
        return page

    def _build_setting_page(self) -> QScrollArea:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        page = QWidget(scroll)
        page.setObjectName("ScrollContent")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        cfg_box = QGroupBox("Configuration", page)
        cfg_layout = QVBoxLayout(cfg_box)
        cfg_layout.setSpacing(8)

        cfg_layout.addWidget(QLabel("Config File:", cfg_box))
        self.setting_config_path_lbl = QLabel(str(self.config_path), cfg_box)
        self.setting_config_path_lbl.setWordWrap(True)
        self.setting_config_path_lbl.setStyleSheet("color: #354759;")
        cfg_layout.addWidget(self.setting_config_path_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.setting_save_btn = QPushButton("Save", cfg_box)
        self.setting_save_btn.setObjectName("ActionSecondary")
        self.setting_save_btn.clicked.connect(self.save_current_config)
        self.setting_load_btn = QPushButton("Load", cfg_box)
        self.setting_load_btn.setObjectName("ActionSecondary")
        self.setting_load_btn.clicked.connect(self.load_saved_config)
        self.setting_reset_btn = QPushButton("Reset", cfg_box)
        self.setting_reset_btn.setObjectName("ActionSecondary")
        self.setting_reset_btn.clicked.connect(self.reset_default_config)
        btn_row.addWidget(self.setting_save_btn)
        btn_row.addWidget(self.setting_load_btn)
        btn_row.addWidget(self.setting_reset_btn)
        cfg_layout.addLayout(btn_row)

        note = QLabel(
            "Save writes current GUI settings to disk. "
            "Load reloads the saved file. "
            "Reset restores default settings.",
            cfg_box,
        )
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 11px; color: #546677;")
        cfg_layout.addWidget(note)

        exec_row = QHBoxLayout()
        exec_row.addWidget(QLabel("Execution Mode:", cfg_box))
        self.execution_mode_combo = _NoWheelComboBox(cfg_box)
        self.execution_mode_combo.addItem("Foreground", "foreground")
        self.execution_mode_combo.addItem("Semi-Background", "semi_background")
        self.execution_mode_combo.addItem("Semi-Background 2", "semi_background_2")
        self.execution_mode_combo.addItem("Direct Bridge", "direct_bridge")
        exec_idx = self.execution_mode_combo.findData(self.cfg.window.execution_mode)
        self.execution_mode_combo.setCurrentIndex(max(0, exec_idx))
        self.execution_mode_combo.currentIndexChanged.connect(self._update_bridge_options_enabled)
        exec_row.addWidget(self.execution_mode_combo, 1)
        cfg_layout.addLayout(exec_row)
        layout.addWidget(cfg_box)

        self.bridge_options_box = QGroupBox("Direct Bridge Options", page)
        battle_box = self.bridge_options_box
        battle_layout = QVBoxLayout(battle_box)
        battle_layout.setSpacing(8)

        self.bridge_bypass_skip_check = QCheckBox("Bypass Animation", battle_box)
        self.bridge_bypass_skip_check.setChecked(bool(self.cfg.window.bypass_skip_lock))
        battle_layout.addWidget(self.bridge_bypass_skip_check)

        spd_row = QHBoxLayout()
        spd_row.addWidget(QLabel("Global Speed Modifier (1.0x - 10.0x):", battle_box))
        self.bridge_time_scale_spin = QDoubleSpinBox(battle_box)
        self.bridge_time_scale_spin.setRange(MIN_TIME_SCALE, MAX_TIME_SCALE)
        self.bridge_time_scale_spin.setSingleStep(0.1)
        self.bridge_time_scale_spin.setToolTip(
            "Global Unity Time.timeScale (1.0x–10.0x). 2x–4x is generally smooth; "
            "5x–10x is experimental and may cause animation or transition stutter."
        )
        self.bridge_time_scale_spin.setValue(
            max(MIN_TIME_SCALE, min(MAX_TIME_SCALE, float(self.cfg.window.battle_time_scale)))
        )
        spd_row.addWidget(self.bridge_time_scale_spin)
        battle_layout.addLayout(spd_row)

        int_row = QHBoxLayout()
        int_row.addWidget(QLabel("Min Battle Interval (s):", battle_box))
        self.bridge_min_interval_spin = QDoubleSpinBox(battle_box)
        self.bridge_min_interval_spin.setRange(0.0, 30.0)
        self.bridge_min_interval_spin.setSingleStep(0.5)
        self.bridge_min_interval_spin.setValue(max(0.0, float(self.cfg.window.min_battle_interval_sec)))
        int_row.addWidget(self.bridge_min_interval_spin)
        battle_layout.addLayout(int_row)

        self.bridge_toggle_noa_btn = QPushButton("Toggle NoaDebugger Overlay", battle_box)
        self.bridge_toggle_noa_btn.setObjectName("ActionSecondary")
        self.bridge_toggle_noa_btn.clicked.connect(self._toggle_noa_debugger_clicked)
        battle_layout.addWidget(self.bridge_toggle_noa_btn)

        plugin_row = QHBoxLayout()
        self.bridge_install_plugin_btn = QPushButton("Install / Update Bridge Plugin...", battle_box)
        self.bridge_install_plugin_btn.setObjectName("ActionSecondary")
        self.bridge_install_plugin_btn.clicked.connect(self._install_bridge_plugin_clicked)
        plugin_row.addWidget(self.bridge_install_plugin_btn)

        self.bridge_uninstall_plugin_btn = QPushButton("Uninstall Bridge...", battle_box)
        self.bridge_uninstall_plugin_btn.setObjectName("ActionSecondary")
        self.bridge_uninstall_plugin_btn.clicked.connect(self._uninstall_bridge_plugin_clicked)
        plugin_row.addWidget(self.bridge_uninstall_plugin_btn)
        battle_layout.addLayout(plugin_row)

        layout.addWidget(battle_box)
        self._update_bridge_options_enabled()
        layout.addStretch(1)
        scroll.setWidget(page)
        return scroll

    def _update_bridge_options_enabled(self) -> None:
        is_bridge = str(self.execution_mode_combo.currentData() or "") == "direct_bridge"
        self.bridge_options_box.setEnabled(True)
        for widget in (
            self.bridge_bypass_skip_check,
            self.bridge_time_scale_spin,
            self.bridge_min_interval_spin,
            self.bridge_toggle_noa_btn,
        ):
            widget.setEnabled(is_bridge)
        self.bridge_install_plugin_btn.setEnabled(True)
        self.bridge_uninstall_plugin_btn.setEnabled(True)

    def _build_team_solver_page(self) -> QScrollArea:
        from muvluv_assist.data.master_db import load_master_db
        from muvluv_assist.solver.roster import RosterEntry, character_display_name, load_roster

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget(scroll)
        content.setObjectName("ScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        self._solver_roster: dict[int, RosterEntry] = {}
        self._solver_roster_path = self.config_path.parent / "roster.yaml"
        self._solver_rows: list[tuple[int, int, str, QWidget, QCheckBox, QSpinBox, _NoWheelComboBox]] = []

        self.solver_status_lbl = QLabel("", content)
        self.solver_status_lbl.setWordWrap(True)
        self.solver_status_lbl.setStyleSheet("color: #354759; font-size: 11px;")
        layout.addWidget(self.solver_status_lbl)

        if self._solver_db is not None:
            try:
                self._solver_roster = load_roster(self._solver_roster_path, self._solver_db)
                self.solver_status_lbl.setText(
                    f"MasterDB loaded ({len(self._solver_db.tables.get('CharacterMaster', []))} units)."
                )
            except Exception as exc:
                self.solver_status_lbl.setText(f"Offline MasterDB unavailable: {exc}")
        else:
            self.solver_status_lbl.setText(f"Offline MasterDB unavailable: {self._solver_db_error}")

        # --- My Roster ---
        roster_box = QGroupBox("My Roster", content)
        r_layout = QVBoxLayout(roster_box)
        filter_row = QHBoxLayout()
        self.solver_search_input = QLineEdit(roster_box)
        self.solver_search_input.setPlaceholderText("Search unit...")
        self.solver_search_input.textChanged.connect(self._filter_solver_roster)
        self.solver_attr_filter = _NoWheelComboBox(roster_box)
        for attr_id, attr_name in ((0, "All"), (1, "Aggressive"), (2, "Smart"), (3, "Shy"), (4, "Cute"), (5, "Comical"), (6, "Clever")):
            self.solver_attr_filter.addItem(attr_name, attr_id)
        self.solver_attr_filter.currentIndexChanged.connect(self._filter_solver_roster)
        filter_row.addWidget(self.solver_search_input, 1)
        filter_row.addWidget(self.solver_attr_filter)
        r_layout.addLayout(filter_row)

        helper_row = QHBoxLayout()
        self.solver_bulk_lv_spin = QSpinBox(roster_box)
        self.solver_bulk_lv_spin.setRange(1, 300)
        self.solver_bulk_lv_spin.setValue(100)
        self.solver_bulk_lv_btn = QPushButton("Set Owned Level", roster_box)
        self.solver_bulk_lv_btn.setObjectName("ActionSecondary")
        self.solver_bulk_lv_btn.clicked.connect(self._apply_bulk_owned_level)
        self.solver_save_roster_btn = QPushButton("Save Roster", roster_box)
        self.solver_save_roster_btn.setObjectName("ActionSecondary")
        self.solver_save_roster_btn.clicked.connect(self._save_solver_roster)
        self.solver_sync_roster_btn = QPushButton("Sync Roster from Game", roster_box)
        self.solver_sync_roster_btn.setObjectName("ActionSecondary")
        self.solver_sync_roster_btn.clicked.connect(self._sync_roster_from_game)
        helper_row.addWidget(self.solver_bulk_lv_spin)
        helper_row.addWidget(self.solver_bulk_lv_btn)
        helper_row.addStretch(1)
        helper_row.addWidget(self.solver_sync_roster_btn)
        helper_row.addWidget(self.solver_save_roster_btn)
        r_layout.addLayout(helper_row)

        roster_scroll = QScrollArea(roster_box)
        roster_scroll.setWidgetResizable(True)
        roster_scroll.setMinimumHeight(170)
        roster_inner = QWidget(roster_scroll)
        roster_inner.setObjectName("ScrollContent")
        roster_list_layout = QVBoxLayout(roster_inner)
        roster_list_layout.setContentsMargins(2, 2, 2, 2)
        roster_list_layout.setSpacing(3)

        if self._solver_db is not None:
            base_by_id = self._solver_db.by_id("CharacterBaseMaster")
            rarities = self._solver_db.enums.get("CharacterRarities", {}).get("values", {"R": 1, "SR": 3, "SSR": 5, "UR": 7, "LR": 9})
            for crow in self._solver_db.tables.get("CharacterMaster", []):
                cid = int(crow["Id"])
                attr = int(crow.get("Attribute") or 0)
                disp = character_display_name(crow, base_by_id)
                entry = self._solver_roster.get(cid, RosterEntry(character_id=cid))

                row_w = QWidget(roster_inner)
                row_l = QHBoxLayout(row_w)
                row_l.setContentsMargins(2, 1, 2, 1)
                chk = QCheckBox(disp, row_w)
                chk.setChecked(entry.owned)
                lv_spin = QSpinBox(row_w)
                lv_spin.setRange(1, 300)
                lv_spin.setValue(entry.level)
                rar_cb = _NoWheelComboBox(row_w)
                for rname, rval in rarities.items():
                    if int(rval) > 0:
                        rar_cb.addItem(str(rname).upper(), int(rval))
                ridx = rar_cb.findData(entry.rarity)
                rar_cb.setCurrentIndex(max(0, ridx))
                row_l.addWidget(chk, 1)
                row_l.addWidget(QLabel("Lv", row_w))
                row_l.addWidget(lv_spin)
                row_l.addWidget(rar_cb)
                roster_list_layout.addWidget(row_w)
                self._solver_rows.append((cid, attr, disp.lower(), row_w, chk, lv_spin, rar_cb))
        roster_list_layout.addStretch(1)
        roster_scroll.setWidget(roster_inner)
        r_layout.addWidget(roster_scroll)
        layout.addWidget(roster_box)

        # --- Target Stage ---
        stage_box = QGroupBox("Target Stage", content)
        s_layout = QVBoxLayout(stage_box)
        s_row = QHBoxLayout()
        self.solver_tower_combo = _NoWheelComboBox(stage_box)
        for attr_id, attr_name in ((0, "All Simulation"), (1, "Aggressive"), (2, "Smart"), (3, "Shy"), (4, "Cute"), (5, "Comical"), (6, "Clever")):
            self.solver_tower_combo.addItem(attr_name, attr_id)
        self.solver_stage_spin = QSpinBox(stage_box)
        self.solver_stage_spin.setRange(1, 500)
        self.solver_stage_spin.setValue(1)
        self.solver_inspect_btn = QPushButton("Inspect Stage", stage_box)
        self.solver_inspect_btn.setObjectName("ActionSecondary")
        self.solver_inspect_btn.clicked.connect(self._inspect_solver_stage)
        s_row.addWidget(self.solver_tower_combo, 1)
        s_row.addWidget(QLabel("Stage #:", stage_box))
        s_row.addWidget(self.solver_stage_spin)
        s_row.addWidget(self.solver_inspect_btn)
        s_layout.addLayout(s_row)
        self.solver_stage_summary = QLabel("Select a stage and click Inspect Stage.", stage_box)
        self.solver_stage_summary.setWordWrap(True)
        s_layout.addWidget(self.solver_stage_summary)
        layout.addWidget(stage_box)

        # --- Solver ---
        solve_box = QGroupBox("Counter-Team Solver", content)
        sv_layout = QVBoxLayout(solve_box)
        ctrl_row = QHBoxLayout()
        self.solver_owned_only_check = QCheckBox("Owned Only", solve_box)
        self.solver_owned_only_check.setChecked(True)
        self.solver_solve_btn = QPushButton("Solve Best Team", solve_box)
        self.solver_solve_btn.setObjectName("ActionPrimary")
        self.solver_solve_btn.clicked.connect(self._run_team_solver)
        ctrl_row.addWidget(self.solver_owned_only_check)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(self.solver_solve_btn)
        sv_layout.addLayout(ctrl_row)

        self.solver_results_container = QWidget(solve_box)
        self.solver_results_layout = QVBoxLayout(self.solver_results_container)
        self.solver_results_layout.setContentsMargins(0, 0, 0, 0)
        self.solver_results_layout.setSpacing(8)
        self.solver_results_lbl = QLabel("Click Solve Best Team to view recommendations.", self.solver_results_container)
        self.solver_results_lbl.setWordWrap(True)
        self.solver_results_layout.addWidget(self.solver_results_lbl)
        sv_layout.addWidget(self.solver_results_container)
        layout.addWidget(solve_box)

        layout.addStretch(1)
        scroll.setWidget(content)
        return scroll

    def _filter_solver_roster(self) -> None:
        q = self.solver_search_input.text().strip().lower()
        attr_filter = int(self.solver_attr_filter.currentData() or 0)
        for _cid, attr, disp_lower, row_w, _chk, _lv, _rar in self._solver_rows:
            match_q = not q or q in disp_lower
            match_a = attr_filter == 0 or attr == attr_filter
            row_w.setVisible(match_q and match_a)

    def _apply_bulk_owned_level(self) -> None:
        lv = int(self.solver_bulk_lv_spin.value())
        for _cid, _attr, _disp, _w, chk, lv_spin, _rar in self._solver_rows:
            if chk.isChecked():
                lv_spin.setValue(lv)

    def _sync_solver_roster_from_ui(self) -> None:
        from muvluv_assist.solver.roster import RosterEntry

        for cid, _attr, _disp, _w, chk, lv_spin, rar_cb in self._solver_rows:
            self._solver_roster[cid] = RosterEntry(
                character_id=cid,
                owned=chk.isChecked(),
                level=int(lv_spin.value()),
                rarity=int(rar_cb.currentData() or 1),
            )

    def _save_solver_roster(self) -> None:
        from muvluv_assist.solver.roster import save_roster

        self._sync_solver_roster_from_ui()
        save_roster(self._solver_roster, self._solver_roster_path)
        self.append_log(f"[INFO] Saved roster to {self._solver_roster_path}")

    def _sync_roster_from_game(self) -> None:
        from muvluv_assist.solver.account_sync import (
            format_account_summary,
            parse_account_snapshot,
            save_account_snapshot,
        )
        from muvluv_assist.solver.roster import sync_roster_from_bridge

        ctrl = DirectBridgeInputController(
            cooldown_sec=0.0,
            bridge_url=self.cfg.window.bridge_url,
            timeout_sec=self.cfg.window.bridge_timeout_sec,
        )
        account_payload = ctrl.get_account_snapshot() if hasattr(ctrl, "get_account_snapshot") else None
        snapshot = None
        if isinstance(account_payload, dict) and account_payload.get("ok"):
            snapshot = parse_account_snapshot(account_payload)
            chars = snapshot.characters
        else:
            info = ctrl.get_roster_info() if hasattr(ctrl, "get_roster_info") else None
            if info is None:
                chars = ctrl.get_roster()
                if chars is None:
                    QMessageBox.warning(
                        self,
                        "Sync Roster Failed",
                        f"Direct Bridge is not reachable at {self.cfg.window.bridge_url}/account.",
                    )
                    return
            else:
                chars = info.get("characters")
                if not isinstance(chars, list) or len(chars) == 0:
                    msg = (
                        f"Connected to Direct Bridge, but 0 units were returned "
                        f"(memory_db_ready={info.get('memory_db_ready')}, "
                        f"table_count={info.get('table_count')}, "
                        f"debug={info.get('debug') or info.get('error')})."
                    )
                    self.append_log(f"[WARN] {msg}")
                    QMessageBox.information(self, "Sync Roster", msg)
                    return

        count = sync_roster_from_bridge(self._solver_roster, chars, self._solver_roster_path)
        for cid, _attr, _disp, _w, chk, lv_spin, rar_cb in self._solver_rows:
            e = self._solver_roster.get(cid)
            if e is not None:
                chk.setChecked(e.owned)
                lv_spin.setValue(e.level)
                ridx = rar_cb.findData(e.rarity)
                rar_cb.setCurrentIndex(max(0, ridx))

        if snapshot is not None:
            snap_path = self._solver_roster_path.parent / "account_snapshot.json"
            save_account_snapshot(snapshot, snap_path)
            summary = format_account_summary(snapshot)
            self.append_log(f"[INFO] Full account synced ({summary})")
        else:
            self.append_log(f"[INFO] Synced {count} owned units from MemoryDB")

    def _inspect_solver_stage(self) -> None:
        from muvluv_assist.solver.analyzer import analyze_simulation_stage

        if self._solver_db is None:
            self.solver_stage_summary.setText("MasterDB not loaded.")
            return
        try:
            tower_attr = int(self.solver_tower_combo.currentData() or 0)
            stage_num = int(self.solver_stage_spin.value())
            report = analyze_simulation_stage(self._solver_db, tower_attr or None, stage_num)
            lines = [f"{report.stage_label} (Avg SPD: {report.avg_enemy_spd:.0f})"]
            for idx, s in enumerate(report.slots):
                pos = "Front" if idx < 3 else "Back"
                if s is None:
                    lines.append(f"  {pos} {(idx % 3) + 1}: [Empty]")
                else:
                    boss_tag = " [BOSS]" if s.is_boss else ""
                    threats = f" | {', '.join(s.threat_tags)}" if s.threat_tags else ""
                    lines.append(f"  {pos} {(idx % 3) + 1}: {s.name} ({s.attribute_name}/{s.role_name}){boss_tag}{threats}")
            self.solver_stage_summary.setText("\n".join(lines))
        except Exception as exc:
            self.solver_stage_summary.setText(f"Stage lookup failed: {exc}")

    def _run_team_solver(self) -> None:
        from muvluv_assist.solver.analyzer import analyze_simulation_stage
        from muvluv_assist.solver.matcher import recommend_teams

        if self._solver_db is None:
            self.solver_results_lbl.setText("MasterDB not loaded.")
            return
        self._sync_solver_roster_from_ui()
        try:
            tower_attr = int(self.solver_tower_combo.currentData() or 0)
            stage_num = int(self.solver_stage_spin.value())
            report = analyze_simulation_stage(self._solver_db, tower_attr or None, stage_num)
            recs = recommend_teams(
                self._solver_db,
                self._solver_roster,
                report,
                include_unowned=not self.solver_owned_only_check.isChecked(),
                top_k=3,
            )
            while self.solver_results_layout.count():
                item = self.solver_results_layout.takeAt(0)
                if item.widget() is not None:
                    item.widget().deleteLater()

            for rank, rec in enumerate(recs, start=1):
                card = QFrame(self.solver_results_container)
                card.setStyleSheet(
                    "QFrame { background: rgba(234, 247, 251, 210); border: 1px solid #9fd0e6; border-radius: 8px; }"
                )
                c_layout = QVBoxLayout(card)
                c_layout.setContentsMargins(8, 6, 8, 6)
                c_layout.setSpacing(4)

                bonuses = ", ".join(rec.party_bonuses) if rec.party_bonuses else "None"
                hdr = QLabel(f"#{rank} (Score {rec.score}) | {rec.counters_summary} | Bonuses: {bonuses}", card)
                hdr.setWordWrap(True)
                hdr.setStyleSheet("font-weight: 600; color: #0e2438; border: none; background: transparent;")
                c_layout.addWidget(hdr)

                grid = QGridLayout()
                grid.setSpacing(4)
                for idx in range(6):
                    row_i = 0 if idx < 3 else 1
                    col_i = idx % 3
                    pos_lbl = f"F{col_i + 1}" if idx < 3 else f"B{col_i + 1}"
                    uname = rec.slots[idx].name if rec.slots[idx] else "—"
                    pill = QLabel(f"{pos_lbl}: {uname}", card)
                    pill.setWordWrap(True)
                    pill.setStyleSheet(
                        "background: rgba(255, 255, 255, 210); border: 1px solid #bce0f0; "
                        "border-radius: 5px; padding: 3px 6px; font-size: 11px; color: #15283a;"
                    )
                    grid.addWidget(pill, row_i, col_i)
                c_layout.addLayout(grid)

                if rec.warnings:
                    w_lbl = QLabel(f"Warning: {' '.join(rec.warnings)}", card)
                    w_lbl.setWordWrap(True)
                    w_lbl.setStyleSheet("color: #b45309; font-size: 11px; border: none; background: transparent;")
                    c_layout.addWidget(w_lbl)

                self.solver_results_layout.addWidget(card)
        except Exception as exc:
            err_lbl = QLabel(f"Solver failed: {exc}", self.solver_results_container)
            err_lbl.setWordWrap(True)
            self.solver_results_layout.addWidget(err_lbl)

    def _build_maze_dive_page(self) -> QScrollArea:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget(scroll)
        content.setObjectName("ScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 4, 8, 8)
        layout.setSpacing(10)

        # Area Card
        area_box = QGroupBox("Area", content)
        area_layout = QVBoxLayout(area_box)
        area_layout.addWidget(QLabel("Start Area", area_box))
        self.start_area_input = QLineEdit(area_box)
        self.start_area_input.setPlaceholderText("Auto (or enter area number...)")
        self.start_area_input.setValidator(QIntValidator(1, 999, self.start_area_input))
        area_layout.addWidget(self.start_area_input)

        area_layout.addWidget(QLabel("Mode", area_box))
        self.area_mode_current = QRadioButton("Current", area_box)
        self.area_mode_fixed = QRadioButton("Fixed", area_box)
        self.area_mode_progression = QRadioButton("Progression", area_box)
        self.area_mode_group = QButtonGroup(area_box)
        self.area_mode_group.addButton(self.area_mode_current)
        self.area_mode_group.addButton(self.area_mode_fixed)
        self.area_mode_group.addButton(self.area_mode_progression)
        area_layout.addWidget(self.area_mode_current)
        area_layout.addWidget(self.area_mode_fixed)
        area_layout.addWidget(self.area_mode_progression)
        area_layout.addStretch(1)

        # Combat Card
        combat_box = QGroupBox("Combat", content)
        combat_layout = QVBoxLayout(combat_box)
        self.auto_skip_check = QCheckBox("Auto Skip", combat_box)
        combat_layout.addWidget(self.auto_skip_check)
        combat_layout.addWidget(QLabel("On Defeat", combat_box))
        self.defeat_retry_radio = QRadioButton("Retry", combat_box)
        self.defeat_stop_radio = QRadioButton("Stop", combat_box)
        self.defeat_group = QButtonGroup(combat_box)
        self.defeat_group.addButton(self.defeat_retry_radio)
        self.defeat_group.addButton(self.defeat_stop_radio)
        combat_layout.addWidget(self.defeat_retry_radio)
        combat_layout.addWidget(self.defeat_stop_radio)
        combat_layout.addStretch(1)
        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(area_box, 1)
        row1.addWidget(combat_box, 1)
        layout.addLayout(row1)

        # Relic Card
        relic_box = QGroupBox("Relic", content)
        relic_layout = QVBoxLayout(relic_box)
        relic_layout.addWidget(QLabel("Priority", relic_box))
        self.relic_editor = PriorityListEditor([], relic_box, removable=True)
        relic_layout.addWidget(self.relic_editor)

        relic_add_row = QHBoxLayout()
        relic_add_row.setSpacing(6)
        self.relic_search_combo = _NoWheelComboBox(relic_box)
        self.relic_search_combo.setEditable(True)
        self.relic_search_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        if self.relic_search_combo.lineEdit() is not None:
            self.relic_search_combo.lineEdit().setPlaceholderText("Search & add relic...")
            self.relic_search_combo.lineEdit().returnPressed.connect(self._add_selected_relic)
        completer = QCompleter(self.relic_search_combo.model(), self.relic_search_combo)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.relic_search_combo.setCompleter(completer)
        self.relic_add_btn = QPushButton("+", relic_box)
        self.relic_add_btn.setObjectName("ActionPrimary")
        self.relic_add_btn.setFixedWidth(34)
        self.relic_add_btn.clicked.connect(self._add_selected_relic)
        relic_add_row.addWidget(self.relic_search_combo, 1)
        relic_add_row.addWidget(self.relic_add_btn)
        relic_layout.addLayout(relic_add_row)
        self.relic_auto_fill_btn = QPushButton("Auto-Fill Smart Relic Priority", relic_box)
        self.relic_auto_fill_btn.setObjectName("ActionSecondary")
        self.relic_auto_fill_btn.setToolTip("Rank relics from offline MasterDB by rarity & combat value.")
        self.relic_auto_fill_btn.clicked.connect(self._auto_fill_smart_relics)
        relic_layout.addWidget(self.relic_auto_fill_btn)
        self._populate_relic_picker()

        # Route Card
        route_box = QGroupBox("Route", content)
        route_layout = QVBoxLayout(route_box)
        route_layout.addWidget(QLabel("Priority", route_box))
        self.route_editor = PriorityListEditor([], route_box)
        route_layout.addWidget(self.route_editor)
        self.route_smart_risk_check = QCheckBox("Smart Risk Routing (avoid lethal fights)", route_box)
        self.route_smart_risk_check.setToolTip(
            "Uses live squad HP, KO count, and relics to avoid Risky/lethal battles when injured."
        )
        route_layout.addWidget(self.route_smart_risk_check)
        row2 = QHBoxLayout()
        row2.setSpacing(10)
        row2.addWidget(relic_box, 1)
        row2.addWidget(route_box, 1)
        layout.addLayout(row2)

        # Tune Up Card
        tune_box = QGroupBox("Tune Up", content)
        tune_layout = QVBoxLayout(tune_box)
        tune_layout.setSpacing(8)

        # 1. Live Status Header
        status_grid = QGridLayout()
        status_grid.setSpacing(4)
        self.tuneup_area_lbl = QLabel("-", tune_box)
        self.tuneup_node_lbl = QLabel("-", tune_box)
        self.tuneup_runs_lbl = QLabel("0", tune_box)
        status_grid.addWidget(QLabel("Current Maze Level :", tune_box), 0, 0)
        status_grid.addWidget(self.tuneup_area_lbl, 0, 1)
        status_grid.addWidget(QLabel("Current Node :", tune_box), 1, 0)
        status_grid.addWidget(self.tuneup_node_lbl, 1, 1)
        status_grid.addWidget(QLabel("Total Run :", tune_box), 2, 0)
        status_grid.addWidget(self.tuneup_runs_lbl, 2, 1)
        status_grid.setColumnStretch(1, 1)
        tune_layout.addLayout(status_grid)

        tracker_row = QHBoxLayout()
        self.tuneup_tracker_check = QCheckBox("Use Persistent Tracker", tune_box)
        self.tuneup_reset_tracker_btn = QPushButton("Reset Tracker", tune_box)
        self.tuneup_reset_tracker_btn.setObjectName("ActionSecondary")
        self.tuneup_reset_tracker_btn.clicked.connect(self._reset_tuneup_tracker)
        tracker_row.addWidget(self.tuneup_tracker_check)
        tracker_row.addStretch(1)
        tracker_row.addWidget(self.tuneup_reset_tracker_btn)
        tune_layout.addLayout(tracker_row)

        # 2. Tabbed Catalogue Matrix (Tabs -> Sub-Tabs -> Items)
        self._tuneup_item_modes: dict[tuple[str, str, str], str] = {}
        self._active_tuneup_tab: str = "Daily"
        self._active_tuneup_subtab: str = "Skill Report I"

        tab_row = QHBoxLayout()
        tab_row.setSpacing(6)
        self.tuneup_tab_group = QButtonGroup(self)
        self.tuneup_tab_group.setExclusive(True)
        self.tuneup_tab_buttons: dict[str, QPushButton] = {}
        for tab_name in ("Daily", "Mining", "Artifacts", "Type Gear"):
            t_btn = QPushButton(tab_name, tune_box)
            t_btn.setObjectName("TuneUpTabBtn")
            t_btn.setCheckable(True)
            t_btn.clicked.connect(lambda _c=False, t=tab_name: self._on_tuneup_tab_selected(t))
            self.tuneup_tab_group.addButton(t_btn)
            self.tuneup_tab_buttons[tab_name] = t_btn
            tab_row.addWidget(t_btn)
        tune_layout.addLayout(tab_row)

        matrix_row = QHBoxLayout()
        matrix_row.setSpacing(8)

        self.tuneup_subtab_col = QWidget(tune_box)
        self.tuneup_subtab_layout = QVBoxLayout(self.tuneup_subtab_col)
        self.tuneup_subtab_layout.setContentsMargins(0, 0, 0, 0)
        self.tuneup_subtab_layout.setSpacing(6)
        self.tuneup_subtab_group = QButtonGroup(self)
        self.tuneup_subtab_group.setExclusive(True)
        self.tuneup_subtab_buttons: dict[str, QPushButton] = {}
        matrix_row.addWidget(self.tuneup_subtab_col, 0, Qt.AlignmentFlag.AlignTop)

        self.tuneup_items_panel = QFrame(tune_box)
        self.tuneup_items_layout = QVBoxLayout(self.tuneup_items_panel)
        self.tuneup_items_layout.setContentsMargins(6, 6, 6, 6)
        self.tuneup_items_layout.setSpacing(6)
        matrix_row.addWidget(self.tuneup_items_panel, 1)

        tune_layout.addLayout(matrix_row)
        self.tuneup_tab_buttons["Daily"].setChecked(True)
        self._on_tuneup_tab_selected("Daily")

        layout.addWidget(tune_box)

        layout.addStretch(1)
        scroll.setWidget(content)
        return scroll

    def _build_log_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("LogPanel")
        panel.setFixedWidth(310)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        hdr = QLabel("Log", panel)
        hdr.setObjectName("LogHeader")
        hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hdr)

        self.status_label = QLabel("IDLE | Ready", panel)
        self.status_label.setObjectName("PanelStatus")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.log_output = QPlainTextEdit(panel)
        self.log_output.setObjectName("LogText")
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(2000)
        layout.addWidget(self.log_output, 1)

        self.dry_run_check = QCheckBox("Dry Run (no clicks)", panel)
        layout.addWidget(self.dry_run_check)

        self.start_btn = QPushButton("Start", panel)
        self.start_btn.setObjectName("ActionPrimary")
        self.start_btn.clicked.connect(self.start_runner)
        layout.addWidget(self.start_btn)

        btn_row1 = QHBoxLayout()
        btn_row1.setSpacing(6)
        self.pause_btn = QPushButton("Pause (F8)", panel)
        self.pause_btn.setObjectName("ActionSecondary")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self.toggle_pause)

        self.stop_btn = QPushButton("Stop (F9)", panel)
        self.stop_btn.setObjectName("ActionDanger")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_runner)

        btn_row1.addWidget(self.pause_btn)
        btn_row1.addWidget(self.stop_btn)
        layout.addLayout(btn_row1)

        return panel

    def _on_nav_clicked(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        self._update_start_button_for_tab(idx)

    def _update_start_button_for_tab(self, idx: int) -> None:
        running = self._worker is not None and self._worker.isRunning()
        tab_name = _NAV_TABS[idx] if 0 <= idx < len(_NAV_TABS) else ""
        label = _TAB_START_LABELS.get(tab_name)
        if label is not None:
            self.start_btn.setText(label)
            self.start_btn.setToolTip("")
            self.start_btn.setEnabled(not running)
        else:
            self.start_btn.setText("Start")
            self.start_btn.setToolTip(
                "Switch to Main, Maze Dive, Simulation, or Exercises to start"
            )
            self.start_btn.setEnabled(False)

    def _reset_tuneup_tracker(self) -> None:
        TuneUpTracker.load(Path(self.cfg.tune_up.tracker_path)).reset()
        self._refresh_tuneup_items()
        self.append_log("[INFO] Tune-up tracker reset")

    def _populate_relic_picker(self) -> None:
        import re

        self.relic_search_combo.clear()
        db = getattr(self, "_solver_db", None)
        relics: dict[str, str] = {}
        if db is not None:
            for row in db.tables.get("MazeRelicMaster", []):
                names_val = row.get("Names")
                name = ""
                if isinstance(names_val, dict):
                    for v in names_val.values():
                        s = str(v or "").strip()
                        if s:
                            name = s
                            break
                if not name:
                    name = str(row.get("Name") or "").strip()
                if not name or name in relics:
                    continue

                raw_desc = ""
                descs_val = row.get("Descriptions")
                if isinstance(descs_val, dict):
                    def _rarity_key(k: object) -> tuple[int, str]:
                        ks = str(k)
                        return (int(ks) if ks.isdigit() else -1, ks)

                    for k in sorted(descs_val.keys(), key=_rarity_key, reverse=True):
                        s = str(descs_val[k] or "").strip()
                        if s:
                            raw_desc = s
                            break
                if not raw_desc:
                    raw_desc = str(row.get("Description") or row.get("Descriptions") or "")
                clean_desc = re.sub(r"<[^>]+>", "", raw_desc).strip()
                relics[name] = clean_desc

        if relics:
            for name in sorted(relics):
                idx = self.relic_search_combo.count()
                self.relic_search_combo.addItem(name)
                if relics[name]:
                    self.relic_search_combo.setItemData(idx, relics[name], Qt.ItemDataRole.ToolTipRole)
        else:
            for name in sorted(_ALL_RELICS):
                self.relic_search_combo.addItem(name)
        self.relic_search_combo.setCurrentIndex(-1)
        self.relic_search_combo.clearEditText()

    def _add_selected_relic(self) -> None:
        name = self.relic_search_combo.currentText().strip()
        if not name:
            return
        idx = self.relic_search_combo.findText(name)
        tooltip = ""
        if idx >= 0:
            tooltip = str(self.relic_search_combo.itemData(idx, Qt.ItemDataRole.ToolTipRole) or "")
        self.relic_editor.add_item(name, checked=True, tooltip=tooltip)
        self.relic_search_combo.setCurrentIndex(-1)
        self.relic_search_combo.clearEditText()

    def _auto_fill_smart_relics(self) -> None:
        from muvluv_assist.maze.advisor import recommend_relic_priority

        db = getattr(self, "_solver_db", None)
        if db is None:
            try:
                from muvluv_assist.data.master_db import load_master_db

                db = load_master_db()
                self._solver_db = db
            except Exception as exc:
                self.append_log(f"[WARN] Could not load MasterDB for smart relics: {exc}")
                return
        recs = recommend_relic_priority(db, strategy="balanced", limit=25)
        if not recs:
            self.append_log("[WARN] No relics found in MasterDB.")
            return
        self.relic_editor.set_items(
            [(r.name, True) for r in recs],
            tooltips={r.name: f"[Score {r.score:.0f}] {r.description}" for r in recs},
        )
        self.append_log(f"[INFO] Auto-filled top {len(recs)} smart relics from MasterDB")

    def _on_tuneup_tab_selected(self, tab_name: str) -> None:
        self._active_tuneup_tab = tab_name
        while self.tuneup_subtab_layout.count():
            item = self.tuneup_subtab_layout.takeAt(0)
            if item.widget() is not None:
                self.tuneup_subtab_group.removeButton(item.widget())  # type: ignore[arg-type]
                item.widget().deleteLater()
        self.tuneup_subtab_buttons.clear()

        subtabs = _SUBTABS_BY_TAB.get(tab_name, ())
        if not subtabs:
            self.tuneup_subtab_col.setVisible(False)
            self._active_tuneup_subtab = ""
        else:
            self.tuneup_subtab_col.setVisible(True)
            for idx, sub in enumerate(subtabs):
                s_btn = QPushButton(sub, self.tuneup_subtab_col)
                s_btn.setObjectName("NavButton")
                s_btn.setCheckable(True)
                s_btn.setMinimumWidth(115)
                s_btn.clicked.connect(lambda _c=False, s=sub: self._on_tuneup_subtab_selected(s))
                self.tuneup_subtab_group.addButton(s_btn)
                self.tuneup_subtab_buttons[sub] = s_btn
                self.tuneup_subtab_layout.addWidget(s_btn)
                if idx == 0:
                    s_btn.setChecked(True)
                    self._active_tuneup_subtab = sub
        self._refresh_tuneup_items()

    def _on_tuneup_subtab_selected(self, sub_name: str) -> None:
        self._active_tuneup_subtab = sub_name
        self._refresh_tuneup_items()

    def _refresh_tuneup_items(self) -> None:
        while self.tuneup_items_layout.count():
            item = self.tuneup_items_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()

        tab = self._active_tuneup_tab
        sub = self._active_tuneup_subtab
        tracker = (
            TuneUpTracker.load(Path(self.cfg.tune_up.tracker_path))
            if self.cfg.tune_up.use_tracker
            else None
        )
        items = _TUNEUP_ITEMS_BY_TAB_SUBTAB.get((tab, sub), ())
        for name in items:
            row = QHBoxLayout()
            row.setSpacing(6)
            badge = ""
            if tracker is not None:
                prog = tracker.items.get(f"{tab}|{sub}|{name}")
                if prog is not None:
                    if prog.is_maxed:
                        badge = " [LvMAX]"
                    elif prog.current_lv is not None and prog.max_lv is not None:
                        badge = f" [Lv{prog.current_lv}/{prog.max_lv}]"
            lbl = QLabel(f"{name}{badge}", self.tuneup_items_panel)
            combo = _NoWheelComboBox(self.tuneup_items_panel)
            combo.addItems(["Single", "Multiple", "Max", "Skip"])
            current_mode = self._tuneup_item_modes.get((tab, sub, name), "Max")
            combo.setCurrentText(current_mode)
            combo.setFixedWidth(100)
            combo.currentTextChanged.connect(
                lambda val, k=(tab, sub, name): self._tuneup_item_modes.__setitem__(k, val)
            )
            row.addWidget(lbl, 1)
            row.addWidget(combo)
            self.tuneup_items_layout.addLayout(row)
        self.tuneup_items_layout.addStretch(1)

    def _on_panel_updated(self, text: str) -> None:
        self.status_label.setText(text)
        m_run = re.search(r"Run #(\d+)", text)
        m_area = re.search(r"Area (\d+|\?\?\?)", text)
        m_node = re.search(r"Node ([^\s|]+)", text)
        if m_run:
            self.tuneup_runs_lbl.setText(m_run.group(1))
        if m_area and m_area.group(1) != "???":
            self.tuneup_area_lbl.setText(m_area.group(1))
        if m_node and m_node.group(1) != "?/?":
            self.tuneup_node_lbl.setText(m_node.group(1))

    def load_from_config(self, cfg: AppConfig) -> None:
        self.start_area_input.setText(
            str(cfg.start_area.target_area) if cfg.start_area.target_area > 0 else ""
        )
        if cfg.start_area.mode == "fixed":
            self.area_mode_fixed.setChecked(True)
        elif cfg.start_area.mode == "progression":
            self.area_mode_progression.setChecked(True)
        else:
            self.area_mode_current.setChecked(True)

        self.auto_skip_check.setChecked(bool(cfg.combat.auto_skip))
        if cfg.combat.on_defeat == "stop":
            self.defeat_stop_radio.setChecked(True)
        else:
            self.defeat_retry_radio.setChecked(True)

        relic_items: list[tuple[str, bool]] = [(name, True) for name in cfg.relic_priority]
        for fallback in _ALL_RELICS:
            if fallback not in cfg.relic_priority:
                relic_items.append((fallback, False))
        self.relic_editor.set_items(relic_items)

        route_items: list[tuple[str, bool]] = []
        seen_keys: set[str] = set()
        for key in cfg.route.priority:
            seen_keys.add(key)
            route_items.append((_ROUTE_LABELS.get(key, key), True))
        for key, label in _ROUTE_LABELS.items():
            if key not in seen_keys:
                route_items.append((label, False))
        self.route_editor.set_items(route_items)
        self.route_smart_risk_check.setChecked(bool(cfg.route.smart_risk_routing))

        self.tuneup_tracker_check.setChecked(bool(cfg.tune_up.use_tracker))
        self._tuneup_item_modes.clear()
        mode_label_map = {"single": "Single", "multiple": "Multiple", "maximal": "Max"}
        default_label = mode_label_map.get(cfg.tune_up.spend_mode, "Max")
        for rule in cfg.tune_up.priority_queue:
            sub = rule.sub_tab or _infer_sub_tab(rule.tab, rule.item, None) or ""
            if rule.target_mode == "skip":
                val = "Skip"
            elif rule.spend_mode:
                val = mode_label_map.get(rule.spend_mode, default_label)
            else:
                val = default_label
            self._tuneup_item_modes[(rule.tab, sub, rule.item)] = val
        self._refresh_tuneup_items()

        self.dry_run_check.setChecked(bool(cfg.window.dry_run))
        exec_idx = self.execution_mode_combo.findData(cfg.window.execution_mode)
        self.execution_mode_combo.setCurrentIndex(max(0, exec_idx))
        self.bridge_bypass_skip_check.setChecked(bool(cfg.window.bypass_skip_lock))
        self.bridge_time_scale_spin.setValue(
            max(MIN_TIME_SCALE, min(MAX_TIME_SCALE, float(cfg.window.battle_time_scale)))
        )
        self.bridge_min_interval_spin.setValue(max(0.0, float(cfg.window.min_battle_interval_sec)))

        tower_idx = self.sim_tower_combo.findData(cfg.simulation.tower)
        self.sim_tower_combo.setCurrentIndex(max(0, tower_idx))
        self.sim_auto_run_check.setChecked(bool(cfg.simulation.auto_run))
        self.sim_auto_skip_check.setChecked(bool(cfg.simulation.auto_skip))
        self.sim_stop_zero_attempts_check.setChecked(bool(cfg.simulation.stop_on_zero_attempts))
        self.sim_max_defeat_spin.setValue(int(cfg.simulation.max_defeat_retries))
        form_idx = self.sim_auto_form_combo.findData(cfg.simulation.auto_formation)
        self.sim_auto_form_combo.setCurrentIndex(max(0, form_idx))
        self.sim_equip_memory_check.setChecked(bool(cfg.simulation.equip_memory))

        self.extra_collect_all_check.setChecked(bool(cfg.extracurricular.collect_all))
        self.extra_do_all_check.setChecked(bool(cfg.extracurricular.do_all))
        self.extra_idle_collect_check.setChecked(bool(cfg.extracurricular.idle_mining_collect))

        self.daily_run_extracurricular.setChecked(bool(cfg.daily.run_extracurricular))
        self.daily_run_idle.setChecked(bool(cfg.daily.run_idle_mining))
        self.daily_run_sim.setChecked(bool(cfg.daily.run_simulation))
        self.daily_run_exercises.setChecked(bool(cfg.daily.run_exercises))
        self.daily_run_maze.setChecked(bool(cfg.daily.run_maze_dive))

        diff_idx = self.ex_difficulty_combo.findData(cfg.exercises.difficulty)
        self.ex_difficulty_combo.setCurrentIndex(max(0, diff_idx))
        self.ex_auto_skip_check.setChecked(bool(cfg.exercises.auto_skip))
        self.ex_stop_zero_attempts_check.setChecked(bool(cfg.exercises.stop_on_zero_attempts))
        self.ex_max_defeat_spin.setValue(int(cfg.exercises.max_defeat_retries))
        ex_form_idx = self.ex_auto_form_combo.findData(cfg.exercises.auto_formation)
        self.ex_auto_form_combo.setCurrentIndex(max(0, ex_form_idx))
        self.ex_equip_memory_check.setChecked(bool(cfg.exercises.equip_memory))

    def to_config(self) -> AppConfig:
        cfg = deepcopy(self.cfg)
        raw_area = self.start_area_input.text().strip()
        if self.area_mode_progression.isChecked():
            area_mode = "progression"
            target_area = int(raw_area) if raw_area.isdigit() and int(raw_area) >= 1 else 0
        elif self.area_mode_fixed.isChecked():
            area_mode = "fixed"
            target_area = int(raw_area) if raw_area.isdigit() and int(raw_area) >= 1 else 1
        else:
            area_mode = "current"
            target_area = int(raw_area) if raw_area.isdigit() and int(raw_area) >= 1 else 1

        on_defeat = "stop" if self.defeat_stop_radio.isChecked() else "retry"
        selected_relics = self.relic_editor.checked_labels() or list(cfg.relic_priority)

        selected_route_labels = self.route_editor.checked_labels()
        selected_routes = [_ROUTE_KEYS.get(lbl, lbl) for lbl in selected_route_labels]
        if not selected_routes:
            selected_routes = list(cfg.route.priority)

        queue: list[TuneUpRule] = []
        label_to_spend = {"Single": "single", "Multiple": "multiple", "Max": "maximal"}
        for tab in ("Daily", "Mining", "Artifacts", "Type Gear"):
            subtabs = _SUBTABS_BY_TAB.get(tab, ())
            sub_iter = subtabs if subtabs else ("",)
            for sub in sub_iter:
                for item in _TUNEUP_ITEMS_BY_TAB_SUBTAB.get((tab, sub), ()):
                    sel = self._tuneup_item_modes.get((tab, sub, item), "Max")
                    if sel == "Skip":
                        queue.append(
                            TuneUpRule(
                                tab=tab,
                                item=item,
                                sub_tab=sub or None,
                                target_mode="skip",
                            )
                        )
                    else:
                        queue.append(
                            TuneUpRule(
                                tab=tab,
                                item=item,
                                sub_tab=sub or None,
                                spend_mode=label_to_spend.get(sel, "maximal"),
                                target_mode="max",
                            )
                        )

        return replace(
            cfg,
            window=replace(
                cfg.window,
                dry_run=self.dry_run_check.isChecked(),
                execution_mode=str(self.execution_mode_combo.currentData() or "semi_background"),
                bypass_skip_lock=self.bridge_bypass_skip_check.isChecked(),
                battle_time_scale=float(self.bridge_time_scale_spin.value()),
                min_battle_interval_sec=float(self.bridge_min_interval_spin.value()),
            ),
            start_area=replace(cfg.start_area, mode=area_mode, target_area=target_area),
            combat=replace(
                cfg.combat,
                auto_skip=self.auto_skip_check.isChecked(),
                on_defeat=on_defeat,
            ),
            relic_priority=selected_relics,
            route=replace(
                cfg.route,
                priority=selected_routes,
                smart_risk_routing=self.route_smart_risk_check.isChecked(),
            ),
            tune_up=replace(
                cfg.tune_up,
                use_tracker=self.tuneup_tracker_check.isChecked(),
                priority_queue=queue,
            ),
            simulation=replace(
                cfg.simulation,
                tower=str(self.sim_tower_combo.currentData() or "all_attributes"),
                auto_run=self.sim_auto_run_check.isChecked(),
                auto_skip=self.sim_auto_skip_check.isChecked(),
                max_defeat_retries=int(self.sim_max_defeat_spin.value()),
                auto_formation=str(self.sim_auto_form_combo.currentData() or "none"),
                equip_memory=self.sim_equip_memory_check.isChecked(),
                stop_on_zero_attempts=self.sim_stop_zero_attempts_check.isChecked(),
            ),
            extracurricular=replace(
                cfg.extracurricular,
                collect_all=self.extra_collect_all_check.isChecked(),
                do_all=self.extra_do_all_check.isChecked(),
                idle_mining_collect=self.extra_idle_collect_check.isChecked(),
            ),
            exercises=replace(
                cfg.exercises,
                difficulty=str(self.ex_difficulty_combo.currentData() or "highest"),
                auto_skip=self.ex_auto_skip_check.isChecked(),
                stop_on_zero_attempts=self.ex_stop_zero_attempts_check.isChecked(),
                max_defeat_retries=int(self.ex_max_defeat_spin.value()),
                auto_formation=str(self.ex_auto_form_combo.currentData() or "none"),
                equip_memory=self.ex_equip_memory_check.isChecked(),
            ),
            daily=replace(
                cfg.daily,
                run_extracurricular=self.daily_run_extracurricular.isChecked(),
                run_idle_mining=self.daily_run_idle.isChecked(),
                run_simulation=self.daily_run_sim.isChecked(),
                run_exercises=self.daily_run_exercises.isChecked(),
                run_maze_dive=self.daily_run_maze.isChecked(),
            ),
        )

    def append_log(self, line: str) -> None:
        self.log_output.appendPlainText(line)

    def _toggle_noa_debugger_clicked(self) -> None:
        try:
            ctrl = DirectBridgeInputController(
                cooldown_sec=0.0,
                bridge_url=self.cfg.window.bridge_url,
                timeout_sec=self.cfg.window.bridge_timeout_sec,
            )
            res = ctrl.toggle_noa_debugger()
            self.append_log(f"[INFO] NoaDebugger visible={res.get('noa_debugger_visible')}")
        except Exception as exc:
            QMessageBox.warning(self, "Direct Bridge", str(exc))

    def _install_bridge_plugin_clicked(self) -> None:
        detected = detect_game_dir()
        start_dir = str(detected) if detected is not None else ""
        chosen_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Muv-Luv Girls Garden X Game Folder",
            start_dir,
        )
        if not chosen_dir:
            return
        chosen_path = Path(chosen_dir)
        auto_bepinex = False
        if chosen_path.is_dir():
            status = inspect_bepinex_status(chosen_path)
            if not status.bepinex_installed:
                reply = QMessageBox.question(
                    self,
                    "Install BepInEx 6 (Unity.IL2CPP x64)?",
                    (
                        f"BepInEx 6 (Unity.IL2CPP x64) was not detected in:\n{chosen_path}\n\n"
                        "Would you like MuvLuvAssist to automatically download and install "
                        "BepInEx 6 alongside MuvLuvBridge.dll?"
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                auto_bepinex = reply == QMessageBox.StandardButton.Yes

        if auto_bepinex:
            result = install_bridge_plugin(chosen_path, auto_install_bepinex=True)
        else:
            result = install_bridge_plugin(chosen_path)
        if result.ok:
            self.append_log(f"[INFO] {result.message}")
            QMessageBox.information(self, "Bridge Plugin Installed", result.message)
        else:
            self.append_log(f"[WARN] {result.message}")
            QMessageBox.warning(self, "Bridge Plugin Install Failed", result.message)

    def _uninstall_bridge_plugin_clicked(self) -> None:
        detected = detect_game_dir()
        start_dir = str(detected) if detected is not None else ""
        chosen_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Muv-Luv Girls Garden X Game Folder to Uninstall Bridge",
            start_dir,
        )
        if not chosen_dir:
            return
        chosen_path = Path(chosen_dir)
        reply = QMessageBox.question(
            self,
            "Remove BepInEx 6 Too?",
            (
                "Remove only MuvLuvBridge.dll, or also remove BepInEx 6 (winhttp.dll & BepInEx/)?\n\n"
                "Yes = Remove BepInEx 6 + MuvLuvBridge.dll\n"
                "No = Remove MuvLuvBridge.dll only"
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Cancel:
            return
        result = uninstall_bridge_plugin(
            chosen_path,
            remove_bepinex=(reply == QMessageBox.StandardButton.Yes),
        )
        if result.ok:
            self.append_log(f"[INFO] {result.message}")
            QMessageBox.information(self, "Bridge Plugin Uninstalled", result.message)
        else:
            self.append_log(f"[WARN] {result.message}")
            QMessageBox.warning(self, "Bridge Plugin Uninstall Failed", result.message)

    def save_current_config(self) -> None:
        try:
            self.cfg = self.to_config()
            save_config(self.cfg, self.config_path)
            self.append_log(f"[INFO] Saved configuration to {self.config_path}")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Save Config Failed", str(exc))

    def load_saved_config(self) -> None:
        try:
            self.cfg = load_config(self.config_path)
            self.load_from_config(self.cfg)
            self.append_log(f"[INFO] Loaded configuration from {self.config_path}")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Load Config Failed", str(exc))

    def reset_default_config(self) -> None:
        self.cfg = AppConfig()
        self.load_from_config(self.cfg)
        self.append_log("[INFO] Reset configuration to defaults (click Save to persist)")

    def start_runner(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        try:
            self.cfg = self.to_config()
            save_config(self.cfg, self.config_path)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Invalid Configuration", str(exc))
            return

        cur_idx = self.stack.currentIndex()
        tab_name = _NAV_TABS[cur_idx] if 0 <= cur_idx < len(_NAV_TABS) else ""
        active_mode = _TAB_WORKER_MODES.get(tab_name, "maze")
        worker = (
            self._worker_factory(self.cfg, self.log_dir, self.verbose)
            if self._worker_factory is not None
            else MazeWorker(self.cfg, self.log_dir, verbose=self.verbose, mode=active_mode)
        )
        worker.log_line.connect(self.append_log)
        worker.panel_updated.connect(self._on_panel_updated)
        worker.run_finished.connect(self._on_worker_finished)
        worker.run_failed.connect(self._on_worker_failed)

        self._worker = worker
        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self.status_label.setText("STARTING...")
        worker.start()

    def toggle_pause(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_pause_toggle()

    def stop_runner(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_stop()
            self.stop_btn.setEnabled(False)

    def _on_worker_finished(self, exit_code: int) -> None:
        self.pause_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self._update_start_button_for_tab(self.stack.currentIndex())
        self.status_label.setText(f"IDLE | Finished (exit={exit_code})")

    def _on_worker_failed(self, err: str) -> None:
        self.pause_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self._update_start_button_for_tab(self.stack.currentIndex())
        self.status_label.setText(f"ERROR | {err}")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_stop()
            self._worker.wait(3000)
        super().closeEvent(event)


def launch_ui(
    config_path: Path | None = None,
    *,
    log_dir: Path | None = None,
    verbose: bool = False,
) -> int:
    """Create the Qt application and run the Muv-LuvAssist desktop UI event loop."""
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow(config_path=config_path, log_dir=log_dir, verbose=verbose)
    win.show()
    return int(app.exec())


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for `muvluv-assist-ui`."""
    parser = argparse.ArgumentParser(
        prog="muvluv-assist-ui",
        description="Desktop UI for Muv-Luv Girls Garden X Maze Dive Assistant.",
    )
    parser.add_argument("--config", type=Path, default=None, help="Path to config.yaml")
    parser.add_argument("--log-dir", type=Path, default=None, help="Log directory")
    parser.add_argument("--verbose", action="store_true", help="Stream DEBUG logs to UI")
    args = parser.parse_args(argv)
    return launch_ui(config_path=args.config, log_dir=args.log_dir, verbose=args.verbose)


if __name__ == "__main__":
    raise SystemExit(main())
