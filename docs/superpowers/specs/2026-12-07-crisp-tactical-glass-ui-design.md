# Crisp Tactical Glass UI Redesign — Design Document

**Date:** 2026-12-07  
**Target:** `src/muvluv_assist/ui/` (`theme.py`, `app.py`) & `tests/test_ui.py`  
**Status:** Design Specification (pre-implementation; validated via `spike_ui_approach_a.py`)

---

## 1. Intent & Why

The existing PySide6 desktop shell in `src/muvluv_assist/ui/app.py` (`1180×680`, `Bahnschrift` `12–13.5px`, `QGroupBox` frames inside rounded `NavPanel` / `CenterPanel` / `LogPanel` cards inside `GlassContainer`, stacked `85–95%` opaque fills) mixes bulky desktop-form chrome with overlay aesthetics. In live use alongside the game:

- It occupies 60–70% of the viewport with thick nested borders and empty card whitespace (`Area`, `Combat`, `Route`).
- Tall `Bahnschrift` typography and oversized `16px` indicators make controls look bloated and desktop-Settings-like.
- Stacked high-alpha panels make the frosted shell read as a solid light-blue slab, while the opaque `LogText` fill washes out `mascot.png`.
- Clicking controls leaves Qt's dotted focus outline, and `Relic`/`Route` priority lists give no initial selection cue that rows are reorderable via `▲` / `▼`.

**Goal of this redesign:** Replace the production shell and tab layouts with **Approach A ("Crisp Tactical Glass")**—a compact, minimalist, ImGui-inspired tactical overlay aesthetic rendered in the existing light ice-blue / cyan palette—while preserving 100% of existing runner, worker, config persistence, MasterDB, and `tests/test_ui.py` contracts.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
1. **Compact Footprint:** Shrink default window geometry from `1180×680` (`980×560` min) to **`960×600`** (`840×500` min), giving `Maze Dive` comfortable room so `Area`, `Combat`, `Relic`, `Route`, and `Tune Up` are all cleanly usable without cramping.
2. **Single Frosted Glass Shell (`78%` Alpha):** Replace nested rounded panels with a single `QFrame#GlassContainer` (`rgba(220, 238, 253, 199)`, `8px` radius) divided internally by crisp `1px` hairlines (`rgba(110, 172, 224, 105)`).
3. **`Full Mono` Typography Everywhere:** Use `"Cascadia Mono", "Consolas", monospace` consistently across every widget (`9.5px` base, `10px` nav, `11px` header title, `9.5px` logs/status), enforced both via explicit widget selectors in QSS and `QApplication.setFont(...)` so child controls never fall back to Windows default `Segoe UI`.
4. **Minimal Borderless Header:** `30px` fixed height, top-left title `f"Muv-LuvAssist  |  v{__version__}"` with **no `▼` icon**, and bare minimal `–` / `×` controls on the right.
5. **Focus & Selection Polish:** Eliminate Qt dotted focus rings (`outline: none;` + `Qt.FocusPolicy.NoFocus` on click controls) and pre-select row `0` in `PriorityListEditor` with persistent cyan selection styling (`:selected` and `:selected:!active`) so users immediately see how `▲`/`▼` adjust priority.
6. **Uniform Cards & Zero Horizontal Overflow:** Keep `Relic` and `Route` top- and bottom-aligned without dead whitespace, and guarantee zero horizontal overflow on every tab (`content.sizeHint().width() <= viewport.width()` at `960×600`, specifically including `Maze Dive -> Tune Up -> Mining` with `[LvX/Y]` badges and `Team Solver` roster rows).
7. **Crisp Mascot Readability:** Pre-composite `mascot.png` at height `225` and `0.58` opacity over a translucent log viewport (`rgba(244, 251, 255, 115)`) so she reads clearly in the bottom-right corner while log text stays readable.

### Non-Goals
- Modifying any runner (`maze/`, `simulation/`, `exercises/`, `activities/`, `daily/`), `config.py`, `config.yaml` schema, or `__version__` (`2.7.0`).
- Adding runtime theme/font/alpha switcher buttons to the production header (those controls existed solely for interactive preview in `spike_ui_approach_a.py`).
- Changing PyInstaller asset discovery contracts (`_UI_DIR` and `_resolve_ui_dir` in `muvluv_assist.ui.app`).

### Anti-Goals
- Expanding the window back near `1180px` width to hide layout bugs.
- Using 2-column Tune-Up item grids for long strings (`Mining Rate (Technical Report) [Lv12/20]`) that push scroll pages past the right border.
- Renaming or dropping any existing `MainWindow` attributes relied on by tests (`nav_buttons`, `tuneup_subtab_col`, `tuneup_tab_buttons`, `tuneup_subtab_buttons`, `tuneup_area_lbl`, `tuneup_node_lbl`, `tuneup_runs_lbl`, `bridge_options_box`, `relic_editor`, `route_editor`, `mascot_label`, `size_grip`, etc.).

---

## 3. Approaches Considered

| Approach | Summary | Trade-Offs | Outcome |
|---|---|---|---|
| **A — Crisp Tactical Glass** *(Chosen)* | Keep light ice-blue/cyan palette; flatten nested boxes into one `78%`-alpha glass shell with `1px` hairlines, `30px` borderless header, `Full Mono` (`9.5px`), `4px`-radius `SectionCard` panels, `960×600` geometry. | Requires updating both QSS (`theme.py`) and per-tab layout builders in `app.py`, plus `tests/test_ui.py`. | **Selected** — eliminates mixed-chrome bloat while giving complex widgets (`Relic`/`Route` lists, `Tune Up`, `Team Solver`) clean structure. |
| **B — Pure ImGui Flat Rows** | Dark/flat ungrouped rows with `2px` corners across `840×500`. | Closest literal copy of dark ImGui overlay, but makes `Relic` search/reorder, `Tune Up` matrix, and `Team Solver` roster rows visually cramped. | Rejected. |
| **C — QSS-Only Tightening** | Shrink fonts/paddings inside existing `QGroupBox` + nested panels without changing layouts. | Lowest code diff, but keeps boxes-inside-boxes clutter and empty whitespace in `Area`/`Combat`/`Route`. | Rejected. |

---

## 4. Visual & Structural Specification

### 4.1 Window Shell & Chrome
- **Class:** `MainWindow(QMainWindow)` in `src/muvluv_assist/ui/app.py`.
- **Flags & Attributes:** `Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window`, `Qt.WidgetAttribute.WA_TranslucentBackground = True`.
- **Window Dimensions:**
  - `DEFAULT_WINDOW_WIDTH = 960`, `DEFAULT_WINDOW_HEIGHT = 600`
  - `MIN_WINDOW_WIDTH = 840`, `MIN_WINDOW_HEIGHT = 500`
- **Root Layout:** `margins(6, 6, 6, 6)` containing `self.glass_container` (`QFrame#GlassContainer`).
- **Glass Container:** `background-color: rgba(220, 238, 253, 199)` (`78%` alpha), `border: 1px solid rgba(92, 162, 218, 195)`, `border-radius: 8px`.
- **Inner Shell Grid (`outer`):** `QVBoxLayout(self.glass_container)` with `margins(0, 0, 0, 0)` and `spacing(0)`:
  - Top: `30px` `_build_header_bar()` (`QFrame#HeaderBar`)
  - Body: `QHBoxLayout` with `margins(0, 0, 0, 0)` and `spacing(0)` containing:
    1. Left: `128px` `_build_nav_panel()` (`QFrame#NavPanel`)
    2. Center: `stretch=1` `_build_center_panel()` (`QFrame#CenterPanel`, transparent fill—`1px` dividers live on left Nav and right Log rails)
    3. Right: `244px` `_build_log_panel()` (`QFrame#LogPanel`)
- **Size Grip:** `QSizeGrip(self.glass_container)` (`14×14`), anchored `(glass_container.width() - 18, glass_container.height() - 18)`.

### 4.2 Borderless Header Strip (`30px`)
- `bar = _DraggableHeaderBar(self)`, `setObjectName("HeaderBar")`, `setFixedHeight(30)`.
- `QHBoxLayout` with `margins(10, 0, 6, 0)`, `spacing(6)`.
- **Left:** `QLabel(f"Muv-LuvAssist  |  v{__version__}", bar)` with `objectName("HeaderTitle")` — **no `▼` triangle prefix**.
- **Right:** `addStretch(1)`, followed by `min_btn = QPushButton("–")` (`24×22`, `objectName("WindowCtrlBtn")`, `NoFocus`) and `close_btn = QPushButton("×")` (`24×22`, `objectName("WindowCtrlBtn")`, `setProperty("closeBtn", "true")`, `NoFocus`).
- Window controls remain completely borderless/transparent until hovered; `close_btn` uses a subtle red hover tint (`rgba(239, 68, 68, 46)`).

### 4.3 Typography & Focus/Selection Rules (`src/muvluv_assist/ui/theme.py`)
- **Fonts:** `_FONT_MONO = '"Cascadia Mono", "Consolas", monospace'`.
- **QSS Base Rule (placed before all `#id` overrides):**
  ```css
  QWidget, QLabel, QCheckBox, QRadioButton, QPushButton,
  QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget {
      font-family: "Cascadia Mono", "Consolas", monospace;
      font-size: 9.5px;
  }
  ```
- Plus `QApplication.instance().setFont(QFont("Cascadia Mono", 9))` (with `StyleHint.Monospace`) when initializing the window so unstyled dialogs/widgets match.
- **No Dotted Focus Outline:**
  - QSS includes `outline: none;` on `QWidget`, `QPushButton`, `QCheckBox`, `QRadioButton`, `QComboBox`, `QListWidget`, and `QListWidget::item`.
  - Helper `apply_no_focus(widget)` sets `Qt.FocusPolicy.NoFocus` on checkboxes, radio buttons, navigation buttons, and icon/tool buttons (`▲`, `▼`, `×`, `+`, `–`, `×`, Tune-Up tab/sub-tab pills). Text inputs (`QLineEdit`, `QSpinBox`, `QDoubleSpinBox`, editable `QComboBox`) and `QListWidget` retain click/keyboard input focus cleanly without dotted outlines.
- **Section Cards (`make_section_card(title, parent) -> tuple[QFrame, QVBoxLayout]`):**
  - `card = QFrame(parent)`, `objectName("SectionCard")`: `rgba(242, 250, 255, 135)`, `1px solid rgba(126, 182, 224, 115)`, `border-radius: 4px`.
  - Layout margins `(9, 6, 9, 8)`, spacing `5px`.
  - Uppercase `QLabel(title.upper(), card)` (`objectName("SectionTitle")`, `color: #0e7490`, `font-size: 9.5px`, `font-weight: 700`) + `make_hairline(card)` (`1px` horizontal line `rgba(126, 182, 224, 95)`).
- **Controls & Scrollbar Geometry:**
  - Inputs / buttons / lists: `border-radius: 3px` or `4px`; checkboxes `13×13px` (`border-radius: 3px`); radios `13×13px` (`border-radius: 6px`).
  - Vertical scrollbar: `6px` wide, cyan semi-transparent thumb (`rgba(6, 182, 212, 110)`).
  - Compact action tool buttons (`CompactToolBtn`): `24×24px` fixed.

### 4.4 Left Navigation Rail (`128px`)
- `QFrame#NavPanel`: `setFixedWidth(128)`, `rgba(208, 231, 250, 95)`, `border-right: 1px solid rgba(110, 172, 224, 105)`, `border-bottom-left-radius: 7px`.
- Margins `(6, 8, 6, 8)`, spacing `3px`.
- Active tabs (`Main`, `Maze Dive`, `Simulation`, `Exercises`, `Team Solver`) use `objectName("NavButton")`, `NoFocus`, flat background until hovered/checked; checked draws `border-left: 3px solid #06b6d4` and `rgba(6, 182, 212, 42)` fill.
- `1px` hairline divider (`rgba(110, 172, 224, 105)`), muted `NavPlaceholderBtn` tabs (`Main Quest`, `Event`), `addStretch(1)`, and `Setting` (`NavButton`) pinned at bottom.

### 4.5 Right Log & Action Rail (`244px`)
- `QFrame#LogPanel`: `setFixedWidth(244)`, `background: transparent`, `border-left: 1px solid rgba(110, 172, 224, 105)`, `border-bottom-right-radius: 7px`.
- Margins `(8, 8, 8, 8)`, spacing `6px`.
- **Compact Status Header *(Builder Call #3)*:**
  - Slim `LOG` section title row (`QLabel("LOG")`, `#0e4a66`, `9.5px` bold, `16px` height) directly above a full-width, word-wrapped `self.status_label = QLabel("IDLE | Ready")` (`objectName("PanelStatus")`, `9px` mono, `padding: 3px 6px`, `setWordWrap(True)`, `QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)`).
  - Keeping `self.status_label` on its own wrapped full-width `~228px` line preserves full 71-char `_on_panel_updated` strings (`"Run #3 | Area 050 | ..."`) and `"Finished (exit=0)"` without truncating telemetry or widening `LogPanel` past `244px`.
- **Translucent Log Output:** `self.log_output` (`objectName("LogText")`, `rgba(244, 251, 255, 115)`, `1px solid rgba(126, 182, 224, 115)`, `border-radius: 4px`, `self.log_output.viewport().setAutoFillBackground(False)` + `background: transparent` so mascot shows crisply behind text).
- **Mascot Layering:** `make_mascot_pixmap(mascot_path, target_height=225, opacity=0.58)` renders `mascot.png` with `QPainter.setOpacity(0.58)` into a transparent ARGB pixmap, placed on `self.mascot_label` (child of `self.log_panel`, `WA_TransparentForMouseEvents`, lowered below `self.log_output`, anchored bottom-right inside `self.log_output.geometry()`).
- **Bottom Action Controls:** `self.dry_run_check` (`Dry Run (no clicks)`), `self.start_btn` (`ActionPrimary`), and `QHBoxLayout` with `self.pause_btn` (`Pause (F8)`, `ActionSecondary`) + `self.stop_btn` (`Stop (F9)`, `ActionDanger`). All action buttons have `NoFocus` + `outline: none`.

### 4.6 Center Pane (`~576px` at `960×600`) & Per-Tab Layouts

Each tab lives inside a `QScrollArea` (`widgetResizable(True)`, `ScrollBarAlwaysOff` horizontal, `NoFrame`) whose inner `ScrollContent` uses `margins(10, 8, 10, 8)` and `spacing(8)`. **Every card grid preserves existing copy verbatim and fits cleanly inside `~558px` content width with zero horizontal overflow.**

1. **`PriorityListEditor` (shared by `Relic` & `Route`):**
   - `set_items(...)` automatically selects row `0` whenever `count() > 0` (preserving existing selection when explicitly moved; after `_remove_selected`, selects the nearest remaining row if non-empty).
   - `list_widget` has `setMinimumHeight(96)` and **no `maximumHeight` cap** so when placed in an expanding vertical slot (`addWidget(self.route_editor, 1)` / `addWidget(self.relic_editor, 1)`), `Route` fills flush to `Smart Risk Routing` while `Relic` aligns cleanly above `Search & add relic...` + `Auto-Fill Smart Relic Priority`.
   - Tool buttons (`up_btn`, `down_btn`, `remove_btn`) use `CompactToolBtn` (`24×24`, `NoFocus`).
   - QSS highlights `QListWidget::item:selected` and `QListWidget::item:selected:!active` identically (`background-color: rgba(6, 182, 212, 46); color: #0b2438; border-left: 2px solid #06b6d4;`) so row `0` visibly indicates priority reordering immediately on launch.

2. **`Maze Dive` (`_build_maze_dive_page`):**
   - **Row 1 (`QHBoxLayout`, stretch `13:10`):**
     - `Area` `SectionCard`: `Start [self.start_area_input (58px)]` + `Mode:` on a clean compact top/radio arrangement (`Current`, `Fixed`, `Progression` inline with `NoFocus`).
     - `Combat` `SectionCard`: `self.auto_skip_check` (`Auto Skip`) + inline `On Defeat: ( ) Retry  ( ) Stop` (`NoFocus`).
   - **Row 2 (`QHBoxLayout`, stretch `1:1`):**
     - `Relic` `SectionCard`: `self.relic_editor` (`stretch=1`) + `relic_add_row` (`self.relic_search_combo` + `self.relic_add_btn` `24×24`) + `self.relic_auto_fill_btn` (`Auto-Fill Smart Relic Priority`).
     - `Route` `SectionCard`: `self.route_editor` (`stretch=1`, expanding to eliminate bottom dead gap) + `self.route_smart_risk_check` (`Smart Risk Routing (avoid lethal fights)`).
   - **Row 3 (`Tune Up` `SectionCard` — *Builder Call #2*):**
     - Header, single-line status + tracker strip (`Lv:` `self.tuneup_area_lbl` `| Node:` `self.tuneup_node_lbl` `| Runs:` `self.tuneup_runs_lbl` + stretch + `self.tuneup_tracker_check` + `self.tuneup_reset_tracker_btn`), horizontal `Daily|Mining|Artifacts|Type Gear` tabs (`TuneUpTabBtn`), horizontal `self.tuneup_subtab_col` (`setVisible(False)` when `"Mining"` is selected—preserving `tuneup_subtab_col.isHidden()` contract), and the top 3–4 item rows are directly visible above the fold at `960×600`. Tabs with 5–6 single-column items (`Skill Report I/II`, `Artifacts`) scroll smoothly via `Maze Dive`'s outer `QScrollArea` without introducing nested scrollbars or squishing `Relic`/`Route`.
     - `self.tuneup_items_panel` (`QFrame`, transparent, `margins(0, 2, 0, 0)`, `spacing(4)`): **Single-column item rows** (`QHBoxLayout` per item: `lbl` with `QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)` + `stretch=1`, followed by `_NoWheelComboBox` `setFixedWidth(92)`). This preserves `[LvX/Y]`/`[LvMAX]` badges while guaranteeing `"Mining Rate (Technical Report) [Lv12/20]"` never overflows horizontally.

3. **`Main` (`_build_main_page` — *Builder Call #1*):**
   - Uses full-width compact `SectionCard`s (`~538px` inner width) instead of cramped `254px` half-width cards so existing long checkbox labels fit intact on single lines with zero clipping or rewriting:
     1. `Extracurricular & Idle Mining`: full-width card containing the 3 existing checkboxes + wrapped `gem_note`.
     2. `Daily Routine Sequencer`: full-width card laying out the 5 phase checkboxes in a 2-column inner grid (`1. Extracurricular Activities` + `4. Exercises (Tactical)`, etc.—each `~260px` wide) so height stays ~3 compact rows.
     3. Bottom `QHBoxLayout` (`1:1`): `MemoryDB Daily Status` (`main_status_lbl` wrapped + `refresh_main_status_btn`) + `Background Session (Local RDP)` (`rdp_host_input` + `rdp_launch_btn` + wrapped `rdp_note`).
   - Total height fits cleanly within `600px` with zero horizontal overflow. Preserves all widget attributes (`extra_*`, `daily_run_*`, `main_status_lbl`, `refresh_main_status_btn`, `rdp_*`).

4. **`Simulation` & `Exercises` (`_build_simulation_page`, `_build_exercises_page` — *Builder Call #1*):**
   - Stacked full-width `SectionCard` bands (`Tower Selector` / `Difficulty`, `Run & Defeat Policy`, `Auto Formation`) + bottom wrapped note. Full width (`~538px`) lets `"Stop cleanly when 0 daily attempts remain"`, `"Equip a Memory to each student (on Auto)"`, and `"Max Defeat Retries (0 = stop on 1st defeat): [spinbox]"` sit cleanly on single rows with zero label rewriting and total page height `~320px` (zero scrolling at `960×600`). Preserves all `sim_*` and `ex_*` attributes and `NoFocus` checks.

5. **`Team Solver` (`_build_team_solver_page`):**
   - Top mono status label (`self.solver_status_lbl`), compact `My Roster` (`SectionCard`), `Target Stage` (`SectionCard`), `Counter-Team Solver` (`SectionCard`).
   - **Horizontal fit guarantee on roster rows:** Inside `roster_scroll`, `chk` gets `QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)` (`stretch=1`), `lv_spin` gets `setFixedWidth(56)`, `rar_cb` gets `setFixedWidth(64)` so long character + suit names never trigger horizontal scrollbars or expand past `~576px`.

6. **`Setting` (`_build_setting_page`) & Placeholders (`_build_coming_soon_page`):**
   - `Setting`: `Configuration` `SectionCard` + `self.bridge_options_box` (`Direct Bridge Options` `SectionCard`). `self.bridge_time_scale_spin` and `self.bridge_min_interval_spin` use `setFixedWidth(84)`.
   - Placeholders (`Main Quest`, `Event`): centered italic muted label `"Coming Soon...."` matching `Full Mono`.

---

## 5. Calls Settled During Builder Check

| Builder Question | Call Made | Why |
|---|---|---|
| **1. `Main`, `Simulation`, `Exercises` horizontal fit at `960×600`** | Use full-width stacked `SectionCard`s (`~538px` inner width) on `Simulation`, `Exercises`, and top `Main` (`Extracurricular`, plus 2-column inner checkboxes in `Daily Routine`) while keeping only `MemoryDB Status` + `Local RDP` 2-column at bottom of `Main`. | Preserves 100% of existing verbose checkbox/spinbox labels intact with zero clipping and still fits comfortably above `600px` height. |
| **2. `Tune Up` above-the-fold scope (`6` rows in `Skill Report I`)** | Show `Tune Up` header, status bar, tabs, sub-tabs, and top 3–4 item rows above the fold; let `Maze Dive`'s outer `QScrollArea` scroll the bottom 2 rows cleanly. | Avoids nested scrollboxes inside `Tune Up` and keeps `Relic`/`Route` lists un-squished while matching the prototype feel. |
| **3. `self.status_label` inside `244px` `LogPanel`** | Keep slim `"LOG"` title above a full-width (`~228px`) wrapped `self.status_label` (`9px` mono, `QSizePolicy.Ignored` horizontal) instead of squeezing it beside `"LOG"`. | Preserves full 71-char `_on_panel_updated` telemetry and `"Finished (exit=0)"` assertions without widening `LogPanel` past `244px`. |

---

## 6. Module Decomposition & Cleanup

- **`src/muvluv_assist/ui/theme.py` *(New)*:**
  - Holds UI dimension/alpha constants (`DEFAULT_WINDOW_SIZE`, `MIN_WINDOW_SIZE`, `NAV_WIDTH`, `LOG_WIDTH`, `GLASS_ALPHA`, `MASCOT_HEIGHT`, `MASCOT_OPACITY`, `FONT_MONO`), `build_app_qss(...)`, `apply_app_font(...)`, `apply_no_focus(...)`, `make_hairline(...)`, `make_section_card(...)`, and `make_mascot_pixmap(...)`.
- **`src/muvluv_assist/ui/app.py` *(Refactored)*:**
  - Keeps `_UI_DIR`, `_resolve_ui_dir`, `_DraggableHeaderBar`, `PriorityListEditor`, `_NoWheelComboBox`, `MazeWorker`, `MainWindow`, `main` in place with all public methods/attributes intact.
  - Delegates styling and reusable card/mascot primitives to `muvluv_assist.ui.theme`.
- **`tests/test_ui.py` *(Expanded)*:**
  - Keeps all existing tests passing unchanged.
  - Adds tests pinning `960×600` geometry, `78%` glass alpha (`199`), no `▼` in header title, `Full Mono` QSS base selectors, `outline: none` + `NoFocus` policy on click controls, row-0 initial selection & `:selected:!active` highlight in `Relic`/`Route`, `Route` expanding height policy, and cross-tab horizontal fit (`content.sizeHint().width() <= viewport.width()`, explicitly switching `Maze Dive -> Mining` and checking `Team Solver`).
- **Prototype Cleanup:** Delete throwaway `spike_ui_approach_a.py` once `app.py` migration completes cleanly.

---

## 7. Verification Strategy

1. Unit & widget tests via `pytest tests/test_ui.py -v -W error` under `QT_QPA_PLATFORM=offscreen`.
2. Automated offscreen cross-tab overflow audit asserting `scroll.widget().sizeHint().width() <= scroll.viewport().width()` after forcing layout polish on every page (`Main`, `Maze Dive` across `Daily`/`Mining`/`Artifacts`/`Type Gear`, `Simulation`, `Exercises`, `Team Solver`, `Setting`).
3. Offscreen visual screenshot capture check of the migrated `MainWindow` (or manual launch check) verifying zero clipping, `Tune Up` visibility, `Route`/`Relic` alignment, `Full Mono`, and `78%` translucency.
