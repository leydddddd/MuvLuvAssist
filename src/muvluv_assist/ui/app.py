"""PySide6 desktop UI matching the Muv-LuvAssist v1.0 mockup and wired to MazeRunner."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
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
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from muvluv_assist.config import AppConfig, TuneUpRule, load_config, save_config
from muvluv_assist.logging_setup import AssistLogger
from muvluv_assist.maze.runner import MazeRunner, make_win32_hotkey_checker, resolve_hotkey_vk
from muvluv_assist.vision.ocr import OcrEngine
from muvluv_assist.win32.input import DryRunInputController, FgFlashInputController
from muvluv_assist.win32.window import GameWindowController

_NAV_TABS: tuple[str, ...] = (
    "Main",
    "Main Quest",
    "Maze Dive",
    "Simulation",
    "Exercises",
    "Event",
)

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
_TUNEUP_ITEMS_BY_TAB: dict[str, tuple[str, ...]] = {
    "Daily": (
        "Aggressive Skill Report I",
        "Skill Report I",
        "Skill Report II",
        "Disk",
        "Unit",
    ),
    "Type Gear": (
        "Phys. Type Sensor",
        "EN Type Sensor",
        "Agile Type Sensor",
    ),
    "Mining": (
        "Mining Rate (Training Report)",
        "Mining Rate (Technical Report)",
        "Mining Rate (Funds)",
    ),
    "Artifacts": (
        "Artifact - ATK",
        "Artifact - DEF",
        "Artifact - HP",
    ),
}
_DEFAULT_SUBTAB_BY_ITEM: dict[str, str] = {
    "Aggressive Skill Report I": "Skill Report I",
    "Skill Report I": "Skill Report I",
    "Skill Report II": "Skill Report II",
    "Disk": "Disk",
    "Unit": "Unit",
    "Phys. Type Sensor": "Physical",
    "EN Type Sensor": "EN",
    "Agile Type Sensor": "Agile",
    "Artifact - ATK": "Physical",
    "Artifact - DEF": "Physical",
    "Artifact - HP": "Physical",
}

_APP_QSS = """
QMainWindow, QWidget#RootWidget {
    background-color: #d9e7f4;
    color: #182330;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#HeaderBar {
    background-color: #e4effa;
    border: 1px solid #b5c8dc;
    border-radius: 6px;
}
QFrame#NavPanel, QFrame#CenterPanel, QFrame#LogPanel {
    background-color: #dce9f6;
    border: 1px solid #b5c8dc;
    border-radius: 6px;
}
QPushButton#NavButton {
    background-color: #d3d7dc;
    border: 1px solid #b7bec7;
    border-radius: 6px;
    padding: 10px 14px;
    text-align: right;
    color: #1c2632;
    font-size: 14px;
}
QPushButton#NavButton:hover {
    background-color: #c9d1db;
}
QPushButton#NavButton:checked {
    background-color: #cfd8e3;
    border-left: 5px solid #63e6cb;
    font-weight: 600;
}
QGroupBox {
    background-color: #dfebf7;
    border: 1px solid #b8cbe0;
    border-radius: 6px;
    margin-top: 12px;
    padding: 12px 12px 10px 12px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 6px;
    color: #1d2a38;
}
QLineEdit, QComboBox {
    background-color: #e2f3ea;
    border: 1px solid #b7d2c6;
    border-radius: 6px;
    padding: 5px 10px;
    color: #1b2834;
}
QListWidget {
    background-color: #e2f3ea;
    border: 1px solid #b7d2c6;
    border-radius: 6px;
    padding: 4px;
}
QPlainTextEdit#LogText {
    background-color: #d5e5f4;
    border: 1px solid #b5c8dc;
    border-radius: 4px;
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 11.5px;
    color: #162230;
}
QLabel#LogHeader {
    background-color: #d3d7dc;
    border: 1px solid #b7bec7;
    border-radius: 4px;
    padding: 5px;
    font-weight: 600;
    font-style: italic;
}
QLabel#PanelStatus {
    background-color: #e6f1fa;
    border: 1px solid #b8cbe0;
    border-radius: 4px;
    padding: 5px 8px;
    font-size: 11.5px;
    color: #1b3650;
}
QPushButton#ActionPrimary {
    background-color: #5be3c8;
    border: 1px solid #3ec4aa;
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: 600;
    color: #0e2824;
}
QPushButton#ActionPrimary:hover {
    background-color: #4bd6ba;
}
QPushButton#ActionSecondary {
    background-color: #e2f3ea;
    border: 1px solid #a9c7ba;
    border-radius: 6px;
    padding: 6px 10px;
    color: #1c2c38;
}
QPushButton#ActionSecondary:hover {
    background-color: #d3ebde;
}
QPushButton#ActionDanger {
    background-color: #f3d6db;
    border: 1px solid #d6a4ad;
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: 600;
    color: #551b26;
}
QPushButton#ActionDanger:hover {
    background-color: #ebc2c9;
}
"""


def _infer_sub_tab(tab: str, item: str, explicit_sub_tab: str | None = None) -> str | None:
    if explicit_sub_tab:
        return explicit_sub_tab
    if tab == "Mining":
        return None
    return _DEFAULT_SUBTAB_BY_ITEM.get(item)


class PriorityListEditor(QWidget):
    """Checkable, reorderable priority list with Up/Down buttons."""

    def __init__(self, items: list[tuple[str, bool]], parent: QWidget | None = None) -> None:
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
        btn_col.addStretch(1)
        layout.addLayout(btn_col)

    def set_items(self, items: list[tuple[str, bool]]) -> None:
        self.list_widget.clear()
        for label, checked in items:
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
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


class TuneUpQueueRow(QWidget):
    """Single `(Tab, Item)` dropdown row for the Tune-up priority queue."""

    remove_requested = Signal(object)

    def __init__(
        self,
        tab: str = "Daily",
        item: str = "Aggressive Skill Report I",
        sub_tab: str | None = None,
        spend_mode: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._explicit_sub_tab = sub_tab
        self._spend_mode = spend_mode

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.tab_combo = QComboBox(self)
        self.tab_combo.addItems(list(_TUNEUP_TABS))
        if tab in _TUNEUP_TABS:
            self.tab_combo.setCurrentText(tab)
        self.tab_combo.setMinimumWidth(120)

        self.item_combo = QComboBox(self)
        self.item_combo.setEditable(True)
        self.item_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self.remove_btn = QPushButton("×", self)
        self.remove_btn.setObjectName("ActionSecondary")
        self.remove_btn.setFixedWidth(30)
        self.remove_btn.setToolTip("Remove queue entry")
        self.remove_btn.clicked.connect(lambda: self.remove_requested.emit(self))

        layout.addWidget(self.tab_combo)
        layout.addWidget(self.item_combo, 1)
        layout.addWidget(self.remove_btn)

        self._populate_items(self.tab_combo.currentText(), selected_item=item)
        self.tab_combo.currentTextChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, new_tab: str) -> None:
        self._explicit_sub_tab = None
        self._populate_items(new_tab, selected_item=None)

    def _populate_items(self, tab: str, selected_item: str | None) -> None:
        choices = list(_TUNEUP_ITEMS_BY_TAB.get(tab, ()))
        if selected_item and selected_item not in choices:
            choices.insert(0, selected_item)
        self.item_combo.blockSignals(True)
        self.item_combo.clear()
        self.item_combo.addItems(choices)
        if selected_item:
            self.item_combo.setCurrentText(selected_item)
        self.item_combo.blockSignals(False)

    def to_rule(self) -> TuneUpRule:
        tab = self.tab_combo.currentText().strip() or "Daily"
        item = self.item_combo.currentText().strip() or "Aggressive Skill Report I"
        sub_tab = _infer_sub_tab(tab, item, self._explicit_sub_tab)
        return TuneUpRule(
            tab=tab,
            item=item,
            sub_tab=sub_tab,
            spend_mode=self._spend_mode,
        )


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
    ) -> None:
        super().__init__(parent)
        self.cfg = deepcopy(cfg)
        self.log_dir = Path(log_dir)
        self.verbose = verbose
        self._runner_fn = runner_fn
        self._lock = threading.Lock()
        self._pause_pulses = 0
        self._stop_pulses = 0
        self._pause_vk = resolve_hotkey_vk(self.cfg.runner.pause_hotkey)
        self._stop_vk = resolve_hotkey_vk(self.cfg.runner.stop_hotkey)

    def request_pause_toggle(self) -> None:
        with self._lock:
            self._pause_pulses += 1

    def request_stop(self) -> None:
        with self._lock:
            self._stop_pulses += 1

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
                input_ctrl = FgFlashInputController(
                    cooldown_sec=self.cfg.window.click_cooldown_sec,
                    mouse_down_ms=self.cfg.window.mouse_down_ms,
                    canonical_size=self.cfg.window.canonical_size,
                )
                mode_label = "LIVE"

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
            runner.run_loop(max_steps=1 if self.cfg.window.dry_run else None)
            self.run_finished.emit(0)
        except Exception as exc:  # noqa: BLE001 - surface runtime failure to UI log
            logger.status(f"Worker stopped with error: {exc}")
            self.run_failed.emit(str(exc))
        finally:
            logger.close()


class MainWindow(QMainWindow):
    """Main desktop window implementing the Muv-LuvAssist v1.0 mockup."""

    def __init__(
        self,
        config_path: Path | None = None,
        *,
        log_dir: Path = Path("logs"),
        verbose: bool = False,
        worker_factory: Callable[[AppConfig, Path, bool], MazeWorker] | None = None,
    ) -> None:
        super().__init__()
        self.config_path = config_path or Path("config.yaml")
        self.log_dir = Path(log_dir)
        self.verbose = verbose
        self._worker_factory = worker_factory
        self._worker: MazeWorker | None = None

        if self.config_path.is_file():
            self.cfg = load_config(self.config_path)
        else:
            self.cfg = AppConfig()

        self.setWindowTitle("Muv-LuvAssist v1.0")
        self.resize(1040, 620)
        self.setStyleSheet(_APP_QSS)

        self._build_ui()
        self.load_from_config(self.cfg)

    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        outer.addWidget(self._build_header_bar())

        body = QHBoxLayout()
        body.setSpacing(8)
        body.addWidget(self._build_nav_panel())
        body.addWidget(self._build_center_panel(), 1)
        body.addWidget(self._build_log_panel())
        outer.addLayout(body, 1)

    def _build_header_bar(self) -> QFrame:
        bar = QFrame(self)
        bar.setObjectName("HeaderBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 8, 12, 8)

        title = QLabel("Muv-LuvAssist ❤️   v1.0   27 November 2026", bar)
        title.setStyleSheet("font-style: italic; font-weight: 600; font-size: 14px;")
        layout.addWidget(title)
        layout.addStretch(1)

        close_btn = QPushButton("X", bar)
        close_btn.setFlat(True)
        close_btn.setFixedWidth(28)
        close_btn.setStyleSheet("font-weight: 700; font-size: 14px;")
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

        for idx, name in enumerate(_NAV_TABS):
            btn = QPushButton(name, panel)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            self.nav_group.addButton(btn, idx)
            self.nav_buttons[name] = btn
            layout.addWidget(btn)

        layout.addStretch(1)
        self.nav_group.idClicked.connect(self._on_nav_clicked)
        return panel

    def _build_center_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("CenterPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)

        self.stack = QStackedWidget(panel)
        self.stack.addWidget(self._build_main_placeholder_page())
        self.stack.addWidget(self._build_coming_soon_page())
        self.stack.addWidget(self._build_maze_dive_page())
        self.stack.addWidget(self._build_coming_soon_page())
        self.stack.addWidget(self._build_coming_soon_page())
        self.stack.addWidget(self._build_coming_soon_page())
        layout.addWidget(self.stack)

        maze_idx = _NAV_TABS.index("Maze Dive")
        self.nav_buttons["Maze Dive"].setChecked(True)
        self.stack.setCurrentIndex(maze_idx)
        return panel

    def _build_main_placeholder_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        claim_box = QGroupBox("Auto Claim (Coming Soon)", page)
        claim_layout = QVBoxLayout(claim_box)
        self.auto_claim_checks: dict[str, QCheckBox] = {}
        for label, default_checked in (
            ("Daily", True),
            ("Weekly", False),
            ("Achievement", False),
            ("Extracurricular", False),
            ("Mining", False),
        ):
            chk = QCheckBox(label, claim_box)
            chk.setChecked(default_checked)
            self.auto_claim_checks[label] = chk
            claim_layout.addWidget(chk)
        layout.addWidget(claim_box)

        extra_box = QGroupBox("Extracurricular (Coming Soon)", page)
        extra_layout = QVBoxLayout(extra_box)
        self.extracurricular_do_all = QCheckBox("Do All", extra_box)
        extra_layout.addWidget(self.extracurricular_do_all)
        layout.addWidget(extra_box)

        hint = QLabel("Note: Main automation is planned after Maze Dive verification.", page)
        hint.setStyleSheet("color: #4a5c70; font-style: italic;")
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_coming_soon_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        lbl = QLabel("Coming Soon....", page)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("font-style: italic; font-size: 16px; color: #3d4d5e;")
        layout.addWidget(lbl)
        return page

    def _build_maze_dive_page(self) -> QScrollArea:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget(scroll)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 4, 8, 8)
        layout.setSpacing(10)

        # Area Card
        area_box = QGroupBox("Area", content)
        area_layout = QVBoxLayout(area_box)
        area_layout.addWidget(QLabel("Start Area", area_box))
        self.start_area_input = QLineEdit(area_box)
        self.start_area_input.setPlaceholderText("Input Number Here...")
        self.start_area_input.setValidator(QIntValidator(1, 999, self.start_area_input))
        area_layout.addWidget(self.start_area_input)

        area_layout.addWidget(QLabel("Mode", area_box))
        self.area_mode_current = QRadioButton("Current", area_box)
        self.area_mode_fixed = QRadioButton("Fixed", area_box)
        self.area_mode_group = QButtonGroup(area_box)
        self.area_mode_group.addButton(self.area_mode_current)
        self.area_mode_group.addButton(self.area_mode_fixed)
        area_layout.addWidget(self.area_mode_current)
        area_layout.addWidget(self.area_mode_fixed)
        layout.addWidget(area_box)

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
        layout.addWidget(combat_box)

        # Relic Card
        relic_box = QGroupBox("Relic", content)
        relic_layout = QVBoxLayout(relic_box)
        relic_layout.addWidget(QLabel("Priority", relic_box))
        self.relic_editor = PriorityListEditor([], relic_box)
        relic_layout.addWidget(self.relic_editor)
        layout.addWidget(relic_box)

        # Route Card
        route_box = QGroupBox("Route", content)
        route_layout = QVBoxLayout(route_box)
        route_layout.addWidget(QLabel("Priority", route_box))
        self.route_editor = PriorityListEditor([], route_box)
        route_layout.addWidget(self.route_editor)
        layout.addWidget(route_box)

        # Tune Up Card
        tune_box = QGroupBox("Tune Up", content)
        tune_layout = QVBoxLayout(tune_box)
        tune_layout.addWidget(QLabel("Spend Mode", tune_box))
        self.spend_mode_combo = QComboBox(tune_box)
        self.spend_mode_combo.addItems(["Single", "Multiple", "Maximal"])
        tune_layout.addWidget(self.spend_mode_combo)

        tune_layout.addWidget(QLabel("Priority Queue", tune_box))
        self.tuneup_rows_container = QVBoxLayout()
        self.tuneup_rows_container.setSpacing(6)
        tune_layout.addLayout(self.tuneup_rows_container)
        self.tuneup_rows: list[TuneUpQueueRow] = []

        self.add_tuneup_row_btn = QPushButton("+", tune_box)
        self.add_tuneup_row_btn.setObjectName("ActionSecondary")
        self.add_tuneup_row_btn.clicked.connect(lambda: self._add_tuneup_row())
        tune_layout.addWidget(self.add_tuneup_row_btn)

        note_lbl = QLabel(
            "Note: When item is maxed, moving to the other item on the queue",
            tune_box,
        )
        note_lbl.setWordWrap(True)
        note_lbl.setStyleSheet("font-weight: 400; color: #36495c;")
        tune_layout.addWidget(note_lbl)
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

        btn_row1 = QHBoxLayout()
        btn_row1.setSpacing(6)
        self.start_btn = QPushButton("Start", panel)
        self.start_btn.setObjectName("ActionPrimary")
        self.start_btn.clicked.connect(self.start_runner)

        self.pause_btn = QPushButton("Pause (F8)", panel)
        self.pause_btn.setObjectName("ActionSecondary")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self.toggle_pause)

        self.stop_btn = QPushButton("Stop (F9)", panel)
        self.stop_btn.setObjectName("ActionDanger")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_runner)

        btn_row1.addWidget(self.start_btn)
        btn_row1.addWidget(self.pause_btn)
        btn_row1.addWidget(self.stop_btn)
        layout.addLayout(btn_row1)

        self.save_btn = QPushButton("Save Config", panel)
        self.save_btn.setObjectName("ActionSecondary")
        self.save_btn.clicked.connect(self.save_current_config)
        layout.addWidget(self.save_btn)

        return panel

    def _on_nav_clicked(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)

    def _clear_tuneup_rows(self) -> None:
        for row in self.tuneup_rows:
            self.tuneup_rows_container.removeWidget(row)
            row.deleteLater()
        self.tuneup_rows.clear()

    def _add_tuneup_row(
        self,
        tab: str = "Daily",
        item: str = "Aggressive Skill Report I",
        sub_tab: str | None = None,
        spend_mode: str | None = None,
    ) -> TuneUpQueueRow:
        row = TuneUpQueueRow(
            tab=tab,
            item=item,
            sub_tab=sub_tab,
            spend_mode=spend_mode,
            parent=self,
        )
        row.remove_requested.connect(self._remove_tuneup_row)
        self.tuneup_rows.append(row)
        self.tuneup_rows_container.addWidget(row)
        return row

    def _remove_tuneup_row(self, row: TuneUpQueueRow) -> None:
        if row in self.tuneup_rows:
            self.tuneup_rows.remove(row)
            self.tuneup_rows_container.removeWidget(row)
            row.deleteLater()

    def load_from_config(self, cfg: AppConfig) -> None:
        self.start_area_input.setText(str(cfg.start_area.target_area))
        if cfg.start_area.mode == "fixed":
            self.area_mode_fixed.setChecked(True)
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

        mode_map = {"single": "Single", "multiple": "Multiple", "maximal": "Maximal"}
        self.spend_mode_combo.setCurrentText(mode_map.get(cfg.tune_up.spend_mode, "Maximal"))

        self._clear_tuneup_rows()
        for rule in cfg.tune_up.priority_queue:
            self._add_tuneup_row(
                tab=rule.tab,
                item=rule.item,
                sub_tab=rule.sub_tab,
                spend_mode=rule.spend_mode,
            )

        self.dry_run_check.setChecked(bool(cfg.window.dry_run))

    def to_config(self) -> AppConfig:
        cfg = deepcopy(self.cfg)
        raw_area = self.start_area_input.text().strip()
        target_area = int(raw_area) if raw_area.isdigit() and int(raw_area) >= 1 else 1
        area_mode = "fixed" if self.area_mode_fixed.isChecked() else "current"

        on_defeat = "stop" if self.defeat_stop_radio.isChecked() else "retry"
        selected_relics = self.relic_editor.checked_labels() or list(cfg.relic_priority)

        selected_route_labels = self.route_editor.checked_labels()
        selected_routes = [_ROUTE_KEYS.get(lbl, lbl) for lbl in selected_route_labels]
        if not selected_routes:
            selected_routes = list(cfg.route.priority)

        spend_mode = self.spend_mode_combo.currentText().strip().lower()
        queue = [row.to_rule() for row in self.tuneup_rows]

        return replace(
            cfg,
            window=replace(cfg.window, dry_run=self.dry_run_check.isChecked()),
            start_area=replace(cfg.start_area, mode=area_mode, target_area=target_area),
            combat=replace(
                cfg.combat,
                auto_skip=self.auto_skip_check.isChecked(),
                on_defeat=on_defeat,
            ),
            relic_priority=selected_relics,
            route=replace(cfg.route, priority=selected_routes),
            tune_up=replace(cfg.tune_up, spend_mode=spend_mode, priority_queue=queue),
        )

    def append_log(self, line: str) -> None:
        self.log_output.appendPlainText(line)

    def save_current_config(self) -> None:
        try:
            self.cfg = self.to_config()
            save_config(self.cfg, self.config_path)
            self.append_log(f"[INFO] Saved configuration to {self.config_path}")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Save Config Failed", str(exc))

    def start_runner(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        try:
            self.cfg = self.to_config()
            save_config(self.cfg, self.config_path)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Invalid Configuration", str(exc))
            return

        worker = (
            self._worker_factory(self.cfg, self.log_dir, self.verbose)
            if self._worker_factory is not None
            else MazeWorker(self.cfg, self.log_dir, verbose=self.verbose)
        )
        worker.log_line.connect(self.append_log)
        worker.panel_updated.connect(self.status_label.setText)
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
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.status_label.setText(f"IDLE | Finished (exit={exit_code})")

    def _on_worker_failed(self, err: str) -> None:
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.status_label.setText(f"ERROR | {err}")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_stop()
            self._worker.wait(3000)
        super().closeEvent(event)


def launch_ui(
    config_path: Path | None = None,
    *,
    log_dir: Path = Path("logs"),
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
    parser.add_argument("--log-dir", type=Path, default=Path("logs"), help="Log directory")
    parser.add_argument("--verbose", action="store_true", help="Stream DEBUG logs to UI")
    args = parser.parse_args(argv)
    return launch_ui(config_path=args.config, log_dir=args.log_dir, verbose=args.verbose)


if __name__ == "__main__":
    raise SystemExit(main())
