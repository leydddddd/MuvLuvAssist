# Crisp Tactical Glass UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the bloated `1180×680` nested-card PySide6 desktop shell with the compact **Approach A ("Crisp Tactical Glass")** `960×600`, `78%`-alpha, `Full Mono` UI in `src/muvluv_assist/ui/` while keeping 100% of runner/config/worker behavior and `tests/test_ui.py` contracts intact.

**Architecture:** Extract reusable theme constants, QSS builder, hairline/card factories, focus-policy helper, and pre-composited translucent mascot loader into a focused `src/muvluv_assist/ui/theme.py` module, then migrate `MainWindow` shell, `PriorityListEditor`, and all 8 stack pages in `src/muvluv_assist/ui/app.py` to consume them. Every page uses full-width or balanced `SectionCard` layouts verified under offscreen Qt layout checks at `960×600` to prevent horizontal overflow, focus rings, or dead card whitespace.

**Tech Stack:** Python 3.14, PySide6 (`QtWidgets`, `QtCore`, `QtGui`), pytest (`QT_QPA_PLATFORM=offscreen`)

**Spec:** `docs/superpowers/specs/2026-12-07-crisp-tactical-glass-ui-design.md`

## Global Constraints

- Default window geometry: **`960×600`**, minimum **`840×500`**; single frameless translucent `QFrame#GlassContainer` (`rgba(220, 238, 253, 199)` ≈ `78%` alpha, `border-radius: 8px`).
- Zero nested rounded outer panel boxes: `HeaderBar` (`30px`), `NavPanel` (`128px`), transparent `CenterPanel` (`stretch=1`), and `LogPanel` (`244px`) are separated solely by `1px` hairlines (`rgba(110, 172, 224, 105)`).
- Header title: `f"Muv-LuvAssist  |  v{__version__}"` with **no `▼` icon** and no preview-only `Font`/`Alpha` toggle chrome.
- Typography: **`Full Mono`** (`"Cascadia Mono", "Consolas", monospace`, `9.5px` base, `10px` nav, `11px` header) applied explicitly across all base widget selectors in QSS plus `QApplication.setFont(...)`.
- Focus & selection: `outline: none;` in QSS plus `Qt.FocusPolicy.NoFocus` on click controls (checkboxes, radios, nav/tab/tool/action buttons); `PriorityListEditor` selects row `0` automatically when non-empty and styles `:selected` and `:selected:!active` identically with left cyan accent.
- Preserve all existing public classes (`PriorityListEditor`, `_NoWheelComboBox`, `MazeWorker`, `MainWindow`), PyInstaller paths (`_UI_DIR`, `_resolve_ui_dir`), `__version__` (`2.7.0`), config persistence, and widget attributes tested in `tests/test_ui.py`.

## Review Focus

- **`Maze Dive -> Tune Up -> Mining` horizontal overflow:** Long item labels with `[Lv12/20]` / `[LvMAX]` tracker badges must use single-column rows (`QSizePolicy.Ignored` horizontal stretch on item labels) so `content.sizeHint().width() <= viewport.width()` at `960×600`. *(Pinned by Task 3)*
- **`Team Solver` long roster row overflow:** Long character + suit display names paired with `lv_spin` and `rar_cb` must use `QSizePolicy.Ignored` on unit checkboxes and fixed-width spin/rarity controls so the roster scroll area does not overflow horizontally. *(Pinned by Task 4)*
- **Empty or single-item `PriorityListEditor` boundary:** `set_items([])` must not crash on row-0 auto-selection, and removing the last item via `remove_btn` must leave `currentRow() == -1` cleanly while removing a middle item selects the next valid row. *(Pinned by Task 2)*
- **Long `status_label` telemetry inside narrow `244px` `LogPanel`:** `_on_panel_updated` 71-char status lines and `"ERROR | ..."` strings must word-wrap inside `status_label` (`~228px`) without pushing `LogPanel.width()` past `244px`. *(Pinned by Task 2)*
- **Uniform `Relic` and `Route` list sizing:** `Route`'s `list_widget` must have no `maximumHeight` cap and expand (`stretch=1`) inside `Route` `SectionCard` so there is no dead whitespace gap below `Route` beside `Relic`. *(Pinned by Task 3)*

---

### Task 1: Create `src/muvluv_assist/ui/theme.py` (Theme Constants, QSS, Cards, Focus & Mascot Helpers)

**Files:**
- Create: `src/muvluv_assist/ui/theme.py`
- Modify: `src/muvluv_assist/ui/app.py:234-250` (keep `_resolve_ui_dir` & `_UI_DIR` working for PyInstaller compatibility)
- Test: `tests/test_ui.py`

**Interfaces:**
- Produces in `src/muvluv_assist/ui/theme.py`:
  - Constants: `DEFAULT_WINDOW_SIZE = (960, 600)`, `MIN_WINDOW_SIZE = (840, 500)`, `NAV_WIDTH = 128`, `LOG_WIDTH = 244`, `HEADER_HEIGHT = 30`, `GLASS_ALPHA = 199`, `MASCOT_HEIGHT = 225`, `MASCOT_OPACITY = 0.58`, `FONT_MONO = '"Cascadia Mono", "Consolas", monospace'`
  - `build_app_qss(check_svg: str, chevron_down_svg: str, chevron_up_svg: str, *, glass_alpha: int = GLASS_ALPHA) -> str`
  - `apply_app_font(app: QApplication | None) -> None`
  - `apply_no_focus(widget: QWidget) -> None`
  - `make_hairline(parent: QWidget | None = None, *, orientation: str = "horizontal") -> QFrame`
  - `make_section_card(title: str, parent: QWidget | None = None) -> tuple[QFrame, QVBoxLayout]`
  - `make_mascot_pixmap(mascot_path: Path, *, target_height: int = MASCOT_HEIGHT, opacity: float = MASCOT_OPACITY) -> QPixmap | None`

- [ ] **Step 1: Write failing theme unit tests in `tests/test_ui.py`**

```python
def test_theme_qss_and_helpers_match_crisp_tactical_glass_spec(tmp_path: Path):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QPushButton
    from muvluv_assist.ui import theme

    app = _qt_app()
    assert theme.DEFAULT_WINDOW_SIZE == (960, 600)
    assert theme.MIN_WINDOW_SIZE == (840, 500)
    assert theme.GLASS_ALPHA == 199

    qss = theme.build_app_qss("a/check.svg", "a/down.svg", "a/up.svg")
    assert "rgba(220, 238, 253, 199)" in qss
    assert '"Cascadia Mono", "Consolas", monospace' in qss
    assert "outline: none;" in qss
    assert "QListWidget::item:selected:!active" in qss

    theme.apply_app_font(app)
    assert "Cascadia Mono" in app.font().family() or app.font().styleHint() == app.font().StyleHint.Monospace

    btn = QPushButton("Test")
    theme.apply_no_focus(btn)
    assert btn.focusPolicy() == Qt.FocusPolicy.NoFocus

    card, body = theme.make_section_card("Area")
    assert card.objectName() == "SectionCard"
    assert body.count() == 2  # uppercase SectionTitle + 1px hairline

    img_path = tmp_path / "mascot.png"
    QImage(20, 40, QImage.Format.Format_ARGB32).save(str(img_path))
    pix = theme.make_mascot_pixmap(img_path, target_height=225, opacity=0.58)
    assert pix is not None and pix.height() == 225
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ui.py::test_theme_qss_and_helpers_match_crisp_tactical_glass_spec -v`
Expected: FAIL with `ImportError: cannot import name 'theme' from 'muvluv_assist.ui'`

- [ ] **Step 3: Implement `src/muvluv_assist/ui/theme.py`**

Create `src/muvluv_assist/ui/theme.py` implementing all constants and helpers from the Interfaces block matching Spec Sections 4.1–4.5 (`rgba(220, 238, 253, 199)` glass shell, `border-radius: 8px`, `Full Mono` base QSS selector rule before `#id` overrides, `SectionCard` / `SectionTitle` / `TuneUpTabBtn` / `TuneUpSubTabBtn` / `CompactToolBtn` / `PanelStatus` / `LogText` / `WindowCtrlBtn` rules, `outline: none;` across controls, identical `:selected` and `:selected:!active` cyan selection highlight, and ARGB `QPainter` mascot alpha compositing). Keep `_UI_DIR` and `_resolve_ui_dir` intact in `app.py`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_ui.py::test_theme_qss_and_helpers_match_crisp_tactical_glass_spec -v -W error`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/muvluv_assist/ui/theme.py tests/test_ui.py
git commit -m "feat(ui): add Crisp Tactical Glass theme module and helpers"
```

---

### Task 2: Migrate `MainWindow` Shell, Borderless Header, Rails, Mascot & `PriorityListEditor`

**Files:**
- Modify: `src/muvluv_assist/ui/app.py:250-553,601-688,928-1148,2212-2260`
- Test: `tests/test_ui.py`

**Interfaces:**
- Consumes: `theme.{DEFAULT_WINDOW_SIZE, MIN_WINDOW_SIZE, NAV_WIDTH, LOG_WIDTH, HEADER_HEIGHT, GLASS_ALPHA, MASCOT_HEIGHT, MASCOT_OPACITY, build_app_qss, apply_app_font, apply_no_focus, make_hairline, make_section_card, make_mascot_pixmap}`
- Produces in `src/muvluv_assist/ui/app.py`:
  - `PriorityListEditor` selecting row `0` automatically on non-empty `set_items(...)`, selecting nearest remaining row on `_remove_selected()`, zero `maximumHeight` cap on `list_widget`, and `CompactToolBtn` (`24×24`, `NoFocus`) action buttons.
  - `MainWindow` sized `960×600` (`840×500` min), `HeaderBar` (`30px` fixed height, title `f"Muv-LuvAssist  |  v{__version__}"` with no `▼`, bare `NoFocus` `–` / `×`), `NavPanel` (`128px`), transparent `CenterPanel`, and `LogPanel` (`244px`, slim `"LOG"` title + full-width wrapped `status_label` + transparent-viewport `log_output` + `0.58`-opacity `mascot_label` + `NoFocus` action buttons).

- [ ] **Step 1: Write failing shell & editor tests in `tests/test_ui.py`**

```python
def test_shell_geometry_header_focus_mascot_and_priority_editor_polish(tmp_path: Path):
    from PySide6.QtCore import Qt
    from muvluv_assist.ui.app import MainWindow, PriorityListEditor

    app = _qt_app()
    cfg_path = tmp_path / "config.yaml"
    save_config(AppConfig(), cfg_path)

    win = MainWindow(config_path=cfg_path, log_dir=tmp_path / "logs")
    try:
        win.show()
        app.processEvents()

        assert (win.width(), win.height()) == (960, 600)
        assert (win.minimumWidth(), win.minimumHeight()) == (840, 500)
        assert win.findChild(type(win.status_label), "HeaderTitle").text().startswith("Muv-LuvAssist")
        assert "▼" not in win.findChild(type(win.status_label), "HeaderTitle").text()
        assert win.log_panel.width() == 244

        # Long telemetry wraps cleanly without widening LogPanel beyond 244px
        win._on_panel_updated("Run #3 | Area 050 | Node 9/15 | Ore: 100 | State: LOBBY | Mode: RUNNING")
        app.processEvents()
        assert win.log_panel.width() == 244
        assert win.status_label.wordWrap() is True

        # Clickable chrome uses NoFocus (no dotted focus rectangle)
        assert win.nav_buttons["Maze Dive"].focusPolicy() == Qt.FocusPolicy.NoFocus
        assert win.auto_skip_check.focusPolicy() == Qt.FocusPolicy.NoFocus
        assert win.defeat_retry_radio.focusPolicy() == Qt.FocusPolicy.NoFocus
        assert win.start_btn.focusPolicy() == Qt.FocusPolicy.NoFocus

        # PriorityListEditor default row-0 highlight + boundary safety (empty / single-item)
        assert win.relic_editor.list_widget.currentRow() == 0
        assert win.route_editor.list_widget.currentRow() == 0
        ed = PriorityListEditor([], removable=True)
        assert ed.list_widget.currentRow() == -1
        ed.set_items([("Solo", True)])
        assert ed.list_widget.currentRow() == 0
        ed._remove_selected()
        assert ed.list_widget.count() == 0
        assert ed.list_widget.currentRow() == -1
    finally:
        win.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ui.py::test_shell_geometry_header_focus_mascot_and_priority_editor_polish -v`
Expected: FAIL (currently `1180x680`, title contains `▼`, `log_panel` is `310`, `currentRow() == -1`)

- [ ] **Step 3: Refactor `MainWindow` shell, header, rails, mascot & `PriorityListEditor` in `src/muvluv_assist/ui/app.py`**

- Remove inline `_APP_QSS` and import `theme` helpers (`build_app_qss`, `apply_app_font`, `apply_no_focus`, `make_hairline`, `make_mascot_pixmap`). Keep `_UI_DIR` and `_resolve_ui_dir` intact so `test_resolve_ui_dir_supports_pyinstaller_frozen_bundle` passes unchanged.
- Update `MainWindow.__init__`, `_build_ui`, `_position_mascot`, `_build_header_bar` (`setFixedHeight(HEADER_HEIGHT)`, `objectName("HeaderTitle")`, no `▼`, bare `24×22` `WindowCtrlBtn` buttons with `NoFocus`), `_build_nav_panel` (`NAV_WIDTH = 128`, `make_hairline`, `apply_no_focus`), `_build_center_panel` (transparent shell, `0` outer spacing/margins), and `_build_log_panel` (`LOG_WIDTH = 244`, slim `LOG` label, full-width wrapped `status_label` with `QSizePolicy(Ignored, Minimum)`, transparent viewport on `log_output`, `make_mascot_pixmap`, `apply_no_focus` on `dry_run_check` / `start_btn` / `pause_btn` / `stop_btn`).
- Update `PriorityListEditor`: auto-select row `0` in `set_items` when non-empty; select `min(row, count - 1)` in `_remove_selected`; `setFixedSize(24, 24)` `CompactToolBtn` + `apply_no_focus`; remove any `maximumHeight` cap on `list_widget`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_ui.py -k "shell_geometry or navigation or worker or progression or relic_search or resolve_ui_dir" -v -W error`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/muvluv_assist/ui/app.py tests/test_ui.py
git commit -m "refactor(ui): migrate MainWindow shell and PriorityListEditor to Crisp Tactical Glass"
```

---

### Task 3: Redesign `Maze Dive` Page (`Area`/`Combat`, Uniform `Relic`/`Route`, Overflow-Safe `Tune Up`)

**Files:**
- Modify: `src/muvluv_assist/ui/app.py:2030-2210,2371-2447`
- Test: `tests/test_ui.py`

**Interfaces:**
- Consumes: `theme.{make_section_card, apply_no_focus}` and `PriorityListEditor` from Task 2
- Produces in `src/muvluv_assist/ui/app.py`:
  - Compact `_build_maze_dive_page()` using `SectionCard`s (`Area` + `Combat` side-by-side; `Relic` + `Route` uniform height with `route_editor` stretched `stretch=1` so no dead gap remains below `Route`; `Tune Up` visible at `960×600` with single-line `tuneup_area_lbl`/`tuneup_node_lbl`/`tuneup_runs_lbl` + `Tracker` + `Reset` strip, horizontal `TuneUpTabBtn` tabs, horizontal `tuneup_subtab_col` hidden on `Mining`, and single-column item rows with `QSizePolicy.Ignored` horizontal stretch on item labels + `92px` `_NoWheelComboBox`).

- [ ] **Step 1: Write failing `Maze Dive` layout & `Mining` overflow test in `tests/test_ui.py`**

```python
def test_maze_dive_uniform_route_card_and_no_mining_overflow_at_960x600(tmp_path: Path):
    from PySide6.QtWidgets import QScrollArea
    from muvluv_assist.maze.tuneup_tracker import TuneUpItemProgress, TuneUpTracker
    from muvluv_assist.ui.app import MainWindow

    app = _qt_app()
    cfg = AppConfig()
    cfg.tune_up.tracker_path = str(tmp_path / "tuneup_state.json")
    tracker = TuneUpTracker(path=Path(cfg.tune_up.tracker_path))
    tracker.items["Mining||Mining Rate (Technical Report)"] = TuneUpItemProgress(
        current_lv=12, max_lv=20, is_maxed=False
    )
    tracker.save()

    cfg_path = tmp_path / "config.yaml"
    save_config(cfg, cfg_path)

    win = MainWindow(config_path=cfg_path, log_dir=tmp_path / "logs")
    try:
        win.show()
        win.nav_buttons["Maze Dive"].click()
        app.processEvents()

        # Route card aligns cleanly without collapsing above Smart Risk Routing
        assert win.route_editor.list_widget.maximumHeight() > 1000
        assert win.route_editor.height() >= 96

        # Tune Up header + tabs are visible inside initial 960x600 viewport
        scroll = win.stack.currentWidget()
        assert isinstance(scroll, QScrollArea)
        assert win.tuneup_area_lbl.mapTo(scroll.viewport(), win.tuneup_area_lbl.rect().topLeft()).y() < scroll.viewport().height()

        # Switching to Mining with [Lv12/20] badge must NOT overflow horizontally
        win.tuneup_tab_buttons["Mining"].click()
        app.processEvents()
        assert win.tuneup_subtab_col.isHidden()
        assert scroll.widget().sizeHint().width() <= scroll.viewport().width()
    finally:
        win.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ui.py::test_maze_dive_uniform_route_card_and_no_mining_overflow_at_960x600 -v`
Expected: FAIL (`Route` / `Tune Up` not yet refactored)

- [ ] **Step 3: Refactor `_build_maze_dive_page`, `_on_tuneup_tab_selected`, and `_refresh_tuneup_items` in `src/muvluv_assist/ui/app.py`**

- Replace `QGroupBox` frames with `make_section_card(...)` across `Area`, `Combat`, `Relic`, `Route`, and `Tune Up`.
- Row 1 (`13:10`): `Area` (`Start [58px]` + `Mode:` + inline `Current`/`Fixed`/`Progression` with `apply_no_focus`); `Combat` (`Auto Skip` + inline `On Defeat: Retry / Stop` with `apply_no_focus`).
- Row 2 (`1:1`): `Relic` (`addWidget(self.relic_editor, 1)` + compact `relic_add_row` with `24×24` `relic_add_btn` + `relic_auto_fill_btn`); `Route` (`addWidget(self.route_editor, 1)` + `route_smart_risk_check`).
- Row 3 (`Tune Up`):
  - Single-line status + tracker strip keeping exact attributes `self.tuneup_area_lbl`, `self.tuneup_node_lbl`, `self.tuneup_runs_lbl`, `self.tuneup_tracker_check`, `self.tuneup_reset_tracker_btn`.
  - Horizontal `tab_row` with `TuneUpTabBtn` + `apply_no_focus`.
  - Horizontal `self.tuneup_subtab_col` (`QHBoxLayout` margins `(0, 0, 0, 0)`, spacing `4`) populated in `_on_tuneup_tab_selected` with `TuneUpSubTabBtn` buttons (`apply_no_focus`, no `115px` minimum width!).
  - `_refresh_tuneup_items`: build single-column rows (`lbl` with `QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)` and `stretch=1` + `_NoWheelComboBox` `setFixedWidth(92)`) inside `self.tuneup_items_panel`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_ui.py::test_maze_dive_uniform_route_card_and_no_mining_overflow_at_960x600 tests/test_ui.py::test_main_window_navigation_and_config_editing -v -W error`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/muvluv_assist/ui/app.py tests/test_ui.py
git commit -m "refactor(ui): compact Maze Dive page, align Relic/Route, and fix Mining overflow"
```

---

### Task 4: Migrate Remaining Pages (`Main`, `Simulation`, `Exercises`, `Team Solver`, `Setting`, Placeholders), Cross-Tab Width Check & Prototype Cleanup

**Files:**
- Modify: `src/muvluv_assist/ui/app.py:1149-1848`
- Modify: `tests/test_ui.py`
- Delete (untracked): `spike_ui_approach_a.py`

**Interfaces:**
- Consumes: `theme.{make_section_card, apply_no_focus}`
- Produces in `src/muvluv_assist/ui/app.py`:
  - Compact `SectionCard` layouts for `_build_main_page`, `_build_exercises_page`, `_build_simulation_page`, `_build_coming_soon_page`, `_build_setting_page`, and `_build_team_solver_page` preserving every existing attribute (`extra_*`, `daily_run_*`, `main_status_lbl`, `refresh_main_status_btn`, `rdp_*`, `ex_*`, `sim_*`, `setting_*`, `execution_mode_combo`, `bridge_options_box`, `bridge_*`, `solver_*`) and keeping `sizeHint().width() <= viewport.width()` across every tab at `960×600`.

- [ ] **Step 1: Write failing cross-tab horizontal-fit test at `960×600` in `tests/test_ui.py`**

```python
def test_all_tabs_fit_without_horizontal_overflow_at_960x600(tmp_path: Path, monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QScrollArea
    from muvluv_assist.ui.app import MainWindow

    fake_db = SimpleNamespace(
        tables={
            "CharacterBaseMaster": [{"Id": 1, "Names": {"en": "Meiya Mitsurugi (Long Variant Suit Name)"}}],
            "CharacterMaster": [{"Id": 101, "CharacterBaseId": 1, "Attribute": 1, "Titles": {"en": "Takemikazuchi Type-00R"}}],
            "MazeRelicMaster": [],
        },
        enums={"CharacterRarities": {"values": {"SSR": 5, "UR": 7}}},
        by_id=lambda table: {1: {"Id": 1, "Names": {"en": "Meiya Mitsurugi (Long Variant Suit Name)"}}} if table == "CharacterBaseMaster" else {},
    )
    monkeypatch.setattr("muvluv_assist.data.master_db.load_master_db", lambda **_kw: fake_db)

    app = _qt_app()
    cfg_path = tmp_path / "config.yaml"
    save_config(AppConfig(), cfg_path)

    win = MainWindow(config_path=cfg_path, log_dir=tmp_path / "logs")
    try:
        win.show()
        for tab_name in ("Main", "Maze Dive", "Simulation", "Exercises", "Team Solver", "Setting"):
            win.nav_buttons[tab_name].click()
            app.processEvents()
            page = win.stack.currentWidget()
            if isinstance(page, QScrollArea) and page.widget() is not None:
                assert page.widget().sizeHint().width() <= page.viewport().width(), (
                    f"{tab_name} overflowed horizontally: "
                    f"{page.widget().sizeHint().width()} > {page.viewport().width()}"
                )
        win.nav_buttons["Team Solver"].click()
        app.processEvents()
        solver_page = win.stack.currentWidget()
        inner_scroll = solver_page.findChild(QScrollArea)
        assert inner_scroll is not None and inner_scroll.widget().sizeHint().width() <= inner_scroll.viewport().width()
    finally:
        win.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ui.py::test_all_tabs_fit_without_horizontal_overflow_at_960x600 -v`
Expected: FAIL on unmigrated pages with `Bahnschrift` / `QGroupBox` layouts (or pass setup ready for Step 3; confirm remaining tabs still use `QGroupBox`)

- [ ] **Step 3: Migrate `_build_main_page`, `_build_exercises_page`, `_build_simulation_page`, `_build_coming_soon_page`, `_build_setting_page`, and `_build_team_solver_page` in `src/muvluv_assist/ui/app.py`**

- `_build_main_page`: Full-width `Extracurricular & Idle Mining` `SectionCard`, full-width `Daily Routine Sequencer` `SectionCard` with 2-column inner checkbox grid, and 2-column bottom row (`MemoryDB Daily Status` + `Background Session (Local RDP)`). Preserve `gem_note`, `rdp_note`, and `apply_no_focus` on all checkboxes/buttons.
- `_build_exercises_page` & `_build_simulation_page`: Stacked full-width compact `SectionCard`s (`Difficulty`/`Tower Selector`, `Run & Defeat Policy`, `Auto Formation`) + wrapped note (`apply_no_focus` on checks, `FixedWidth(68)` spinboxes) so verbose labels stay intact with zero horizontal overflow and zero scroll at `960×600`.
- `_build_team_solver_page`: `SectionCard`s for `My Roster`, `Target Stage`, `Counter-Team Solver`. On each unit row inside `roster_scroll`, set `chk.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)` (`stretch=1`), `lv_spin.setFixedWidth(56)`, `rar_cb.setFixedWidth(64)` + `apply_no_focus` so long unit names never widen the viewport.
- `_build_setting_page` & `_build_coming_soon_page`: `Configuration` `SectionCard` + `self.bridge_options_box` `SectionCard` (with `apply_no_focus` and `84px` double spinboxes); clean centered mono `"Coming Soon...."` placeholder.
- Delete untracked `spike_ui_approach_a.py` once verified.

- [ ] **Step 4: Run full `tests/test_ui.py` and confirm zero regressions**

Run: `python -m pytest tests/test_ui.py -v -W error`
Expected: All UI tests PASS (`0` failed, `0` skipped, `0` warnings).

Also verify cross-suite compatibility on untouched UI-adjacent suites:
Run: `python -m pytest tests/test_config_and_logging.py tests/test_ui.py -v -W error`
Expected: PASS (`0` failed).

- [ ] **Step 5: Commit**

```bash
git add src/muvluv_assist/ui/app.py tests/test_ui.py
git commit -m "refactor(ui): migrate Main, Simulation, Exercises, Team Solver, and Setting to Crisp Tactical Glass"
```
