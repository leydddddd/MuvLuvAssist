# Extracurricular Activities, Exercises & Daily Routine Orchestrator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Extracurricular + Idle Mining automation, Exercises (`SchoolTacticalExercise`) automation, and the Main-tab Daily Routine Sequencer + MemoryDB status dashboard across config, UI navigation graph, runners, and PySide6 UI.

**Architecture:** Extend `config.py` with `ExtracurricularConfig`, `ExercisesConfig`, and `DailyRoutineConfig`; enrich `states.py` + `ui_graph.py` with live Unity nodes for `VolunteerWindow`, `VolunteerBulkActivityWindow`, `IdleActivityWindow`, and `SchoolTacticalExercise` (while isolating modals so `PROMO_POPUP` never hijacks them); add dedicated `ExtracurricularRunner`, `ExercisesRunner`, and `DailyRoutineRunner`; wire them into `Main` and `Exercises` tabs in `ui/app.py` alongside live `GET /state` telemetry.

**Tech Stack:** Python 3.14, PySide6, OpenCV/RapidOCR, Direct Bridge HTTP+JSON, pytest, .NET 6 C# (local-only BepInEx plugin).

**Spec:** [docs/superpowers/specs/2026-12-03-daily-activities-exercises-orchestrator-design.md](../specs/2026-12-03-daily-activities-exercises-orchestrator-design.md)

## Global Constraints

- Python `>=3.14`; pytest must pass with `-W error`.
- Gem safety: `allow_gem_refresh=False` and `allow_gem_time_saving=False` by default; runners must never click paid gem refresh/time-skip buttons unless explicitly enabled in config.
- Every FSM action log line includes `[MemoryDB]`, `[UI]`, `[OCR]`, `[MemoryDB/UI]`, or `[OCR/UI]`.
- Graceful fallback when `GET /state` lacks new `extracurricular`/`mining`/`exercises` keys (works with older `MuvLuvBridge.dll` or non-bridge modes).
- Keep `bridge_plugin/` and `re_dump/` `.gitignore`d and **never** commit them to Git.

## Review Focus

1. **Modal vs Feature Misclassification:** `VolunteerWindow`, `VolunteerBulkActivityWindow`, and `IdleActivityWindow` all contain `ModalFrame Variant` and `DialogCloseButton`; `resolve_ui_graph` MUST classify them into `EXTRACURRICULAR` / `IDLE_ACTIVITY` and NEVER misclassify them as `PROMO_POPUP`.
2. **Accidental Gem Spend:** `Scale Button Variant Update` (`"100"`) and `TimeSaving Button Variant` (`"50"`) sit next to `Do All` / `Collect`; neither runner may click them when `allow_gem_refresh` / `allow_gem_time_saving` is `False`.
3. **Extracurricular Entry Naming Quirk:** Quest Hub names the button `Mining` (`GameUi/QuestTop/Container/Mining/Mining`), NOT `Volunteer` or `Extracurricular`; clicking Home's `IdleActivityButton Variant` opens `IdleActivityWindow` instead.
4. **Exercises Result Navigation with Active Skip HUD:** During `SchoolTacticalExercise` victory/defeat, `Skip Button` and `in_battle=True` remain present alongside `Result Navigation/Next Button`; `ui_graph.py` must avoid forcing `COMBAT` on result screens.
5. **Sequential Orchestrator Cancellation & Config Persistence:** Stopping or pausing (`F8`/`F9` or UI Stop button) during step 1 of `DailyRoutineRunner` must halt immediately without launching steps 2–5, and saving/reloading `config.yaml` with older schemas must still work via `_deep_merge`.

---

### Task 1: Config Schemas & Local Bridge Telemetry (`config.py`, `bridge_plugin/Plugin.cs`)

**Files:**
- Modify: `src/muvluv_assist/config.py:13-30,170-200,320-405`
- Modify (local-only, NOT committed): `bridge_plugin/Plugin.cs`
- Test: `tests/test_config_and_logging.py`

**Interfaces:**
- Produces in `src/muvluv_assist/config.py`:
  - `VALID_EXERCISE_DIFFICULTIES = ("highest", "normal", "hard", "expert", "legend", "endless")`
  - `ExtracurricularConfig(enabled: bool = True, collect_all: bool = True, do_all: bool = True, allow_gem_refresh: bool = False, idle_mining_collect: bool = True, allow_gem_time_saving: bool = False)`
  - `ExercisesConfig(difficulty: str = "highest", auto_skip: bool = True, stop_on_zero_attempts: bool = True, max_defeat_retries: int = 1, auto_formation: str = "none", equip_memory: bool = True)`
  - `DailyRoutineConfig(run_extracurricular: bool = True, run_idle_mining: bool = True, run_simulation: bool = True, run_exercises: bool = True, run_maze_dive: bool = False)`
  - Fields on `AppConfig`: `extracurricular: ExtracurricularConfig`, `exercises: ExercisesConfig`, `daily: DailyRoutineConfig`
  - Validation in `validate_config(cfg)` for `exercises.difficulty`, `exercises.auto_formation`, and `exercises.max_defeat_retries >= 0`

- [ ] **Step 1: Write failing tests in `tests/test_config_and_logging.py`**

Add `test_extracurricular_exercises_daily_config_defaults_and_validation()` asserting default values on `AppConfig().extracurricular`, `AppConfig().exercises`, and `AppConfig().daily`, YAML round-trip via `save_config` / `load_config`, and `ValueError` for invalid `exercises.difficulty`, `exercises.auto_formation`, and negative `exercises.max_defeat_retries`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_config_and_logging.py -k "extracurricular" -v -W error`
Expected: FAIL (`AttributeError` / missing dataclasses).

- [ ] **Step 3: Add `ExtracurricularConfig`, `ExercisesConfig`, `DailyRoutineConfig` to `src/muvluv_assist/config.py`**

Add dataclasses, `VALID_EXERCISE_DIFFICULTIES`, `AppConfig` fields, `_construct_dataclass` loading in `_build_config`, and validation checks in `validate_config`.

- [ ] **Step 4: (Local-only) Extend `ReadStateJson()` in `bridge_plugin/Plugin.cs` with `extracurricular`, `mining`, and `exercises` telemetry and verify build**

Read `db.Volunteers` (`done_count`, `doing_count`, `unset_count`), `db.Minings` (`current_level`, `point`, `today_skip_count`), and `db.Tactics` / `db.Locations` / `db.TacticDayResults` / `db.TacticStageResults` (`active_tactic_id`, `attempts_left`, `daily_try_limit`, `best_damage`, `best_damage_pct`, `first_difficult_sequence`). Run `dotnet build bridge_plugin\MuvLuvBridge.csproj -c Release` and confirm 0 compile errors. (Do NOT stage or commit `bridge_plugin/`.)

- [ ] **Step 5: Run pytest and commit public config changes**

Run: `python -m pytest tests/test_config_and_logging.py -v -W error`
Expected: PASS cleanly.
Commit only `src/muvluv_assist/config.py` and `tests/test_config_and_logging.py`.

---

### Task 2: Screen States & Unified UI Navigation Graph (`states.py`, `ui_graph.py`)

**Files:**
- Modify: `src/muvluv_assist/maze/states.py:67-93,225-260`
- Modify: `src/muvluv_assist/maze/ui_graph.py:1-190`
- Test: `tests/test_states.py`, `tests/test_runner.py`

**Interfaces:**
- Produces in `src/muvluv_assist/maze/states.py`:
  - `ScreenState.EXTRACURRICULAR = "EXTRACURRICULAR"`
  - `ScreenState.IDLE_ACTIVITY = "IDLE_ACTIVITY"`
  - `ScreenState.EXERCISES = "EXERCISES"`
- Produces in `src/muvluv_assist/maze/ui_graph.py`:
  - Button keys in `UiNodeMatch.buttons`:
    - Navigation: `"quest_extracurricular"`, `"quest_exercises"`, `"home_idle_activity"`, `"home_tab"`
    - Extracurricular (`VolunteerWindow` & `VolunteerBulkActivityWindow`): `"volunteer_collect_all"`, `"volunteer_do_all"`, `"volunteer_refresh"`, `"volunteer_close"`, `"volunteer_bulk_ok"`, `"volunteer_bulk_cancel"`
    - Idle Activity (`IdleActivityWindow`): `"idle_collect"`, `"idle_time_saving"`, `"idle_close"`
    - Exercises (`SchoolTacticalExercise`): `"exercises_ready"`, `"exercises_exchange"`, `"exercises_right_arrow"`, `"exercises_ranking"`
  - `metadata` keys: `"volunteer_refresh_cost"`, `"idle_time_saving_cost"`, `"volunteer_cards_count"`

- [ ] **Step 1: Write failing tests in `tests/test_states.py`**

Add `test_ui_graph_extracurricular_idle_and_exercises_nodes()` testing `resolve_ui_graph` against captured live `GET /ui` structures for Quest Hub (`Mining`, `TacticExercises`), `VolunteerWindow` (confirming `ScreenState.EXTRACURRICULAR` rather than `PROMO_POPUP`), `VolunteerBulkActivityWindow` (`EXTRACURRICULAR` + `volunteer_bulk_ok`), `IdleActivityWindow` (`IDLE_ACTIVITY` + `idle_collect` + NOT `PROMO_POPUP`), and `SchoolTacticalExercise` (`EXERCISES` + `exercises_ready`).

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_states.py -k "extracurricular" -v -W error`
Expected: FAIL (`AttributeError` on `ScreenState.EXTRACURRICULAR` / wrong inferred state).

- [ ] **Step 3: Implement `ScreenState` members in `states.py` and node rules in `ui_graph.py`**

Add `EXTRACURRICULAR`, `IDLE_ACTIVITY`, and `EXERCISES` to `ScreenState`. In `ui_graph.py`, track `has_volunteer_window`, `has_volunteer_bulk`, and `has_idle_activity` flags so their `ModalFrame Variant` + `DialogCloseButton` nodes never trigger `has_modal -> PROMO_POPUP`, map all live button paths/names/texts, and prioritize `EXTRACURRICULAR` / `IDLE_ACTIVITY` / `EXERCISES` cleanly.

- [ ] **Step 4: Run pytest & commit**

Run: `python -m pytest tests/test_states.py tests/test_runner.py -k "ui_graph or extracurricular or states" -v -W error`
Expected: PASS.
Commit `src/muvluv_assist/maze/states.py`, `src/muvluv_assist/maze/ui_graph.py`, and `tests/test_states.py`.

---

### Task 3: Extracurricular & Idle Mining Runner (`src/muvluv_assist/activities/runner.py`)

**Files:**
- Create: `src/muvluv_assist/activities/__init__.py`
- Create: `src/muvluv_assist/activities/runner.py`
- Test: `tests/test_activities.py`

**Interfaces:**
- Produces:
  - `ExtracurricularRunner(cfg: AppConfig, window_ctrl, input_ctrl, ocr: OcrEngine, logger: AssistLogger, *, hotkey_checker=None, sleep_fn=time.sleep, monotonic_fn=time.monotonic)`
  - Methods: `step_once() -> str`, `run(*, max_steps: int | None = None) -> dict[str, int]` (returns summary `{"collected": ..., "dispatched": ..., "idle_collected": ...}`), attributes `stopped: bool`, `paused: bool`, `done_extracurricular: bool`, `done_idle: bool`

- [ ] **Step 1: Write failing tests in `tests/test_activities.py`**

Test:
1. Full Extracurricular sequence (`Home` → `Quest` → `Mining` → `VolunteerWindow`: `Collect All` → `Do All` → `VolunteerBulkActivityWindow`: `OK` → `Close`) followed by Idle Mining (`HomeButton` → `IdleActivityButton Variant` → `IdleActivityWindow`: `Collect` → `Close`).
2. Gem safety assertion: neither `volunteer_refresh` (`"100"`) nor `idle_time_saving` (`"50"`) is ever clicked when `allow_gem_refresh=False` and `allow_gem_time_saving=False`.
3. MemoryDB fast-path: when `GET /state` reports `extracurricular.done_count == 0` and `unset_count == 0`, skip straight from `VolunteerWindow` / Hub without wasted clicks.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_activities.py -v -W error`
Expected: FAIL (`ModuleNotFoundError: No module named 'muvluv_assist.activities'`).

- [ ] **Step 3: Implement `ExtracurricularRunner` in `src/muvluv_assist/activities/runner.py`**

Implement phase tracking (`"extracurricular"` then `"idle_mining"` according to `cfg.extracurricular`), modal/promo dismissal, `[MemoryDB]`/`[UI]`/`[OCR]` logging, F8/F9 hotkeys, and 25× stall protection.

- [ ] **Step 4: Run tests & commit**

Run: `python -m pytest tests/test_activities.py -v -W error`
Expected: PASS.
Commit `src/muvluv_assist/activities/__init__.py`, `src/muvluv_assist/activities/runner.py`, and `tests/test_activities.py`.

---

### Task 4: Exercises Runner (`src/muvluv_assist/exercises/runner.py`)

**Files:**
- Create: `src/muvluv_assist/exercises/__init__.py`
- Create: `src/muvluv_assist/exercises/runner.py`
- Test: `tests/test_exercises.py`

**Interfaces:**
- Produces:
  - `ExercisesRunner(cfg: AppConfig, window_ctrl, input_ctrl, ocr: OcrEngine, logger: AssistLogger, *, hotkey_checker=None, sleep_fn=time.sleep, monotonic_fn=time.monotonic)`
  - Methods: `step_once() -> str`, `run(*, max_steps: int | None = None) -> int` (returns `completed_runs`), attributes `stopped: bool`, `paused: bool`, `completed_runs: int`

- [ ] **Step 1: Write failing tests in `tests/test_exercises.py`**

Test:
1. Full Exercises loop: `OUTSIDE_MAZE` (`Quest` → `TacticExercises`) → `EXERCISES` (`Ready`) → `QUEST_PREP` (`AutoPartyWindow` + `Deploy`) → `COMBAT` (`trigger_battle_skip()` via Direct Bridge with `bypass_skip_lock=True`, fallback to `[UI]` `Skip Button`) → `VICTORY` (`Next`) → stops cleanly when MemoryDB reports `exercises.attempts_left == 0`.
2. Defeat retry policy (`max_defeat_retries`) and `auto_formation` selection.
3. Fallback OCR path when `exercises.attempts_left` is absent from `/state`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_exercises.py -v -W error`
Expected: FAIL (`ModuleNotFoundError: No module named 'muvluv_assist.exercises'`).

- [ ] **Step 3: Implement `ExercisesRunner` in `src/muvluv_assist/exercises/runner.py`**

Share UI Graph (`resolve_ui_graph`), MemoryDB state polling (`GET /state -> exercises`), `QuestPreparation` / `AutoPartyWindow` handling, Direct Bridge combat skip + pacing, and `[MemoryDB]`/`[UI]`/`[OCR]` logging.

- [ ] **Step 4: Run tests & commit**

Run: `python -m pytest tests/test_exercises.py -v -W error`
Expected: PASS.
Commit `src/muvluv_assist/exercises/__init__.py`, `src/muvluv_assist/exercises/runner.py`, and `tests/test_exercises.py`.

---

### Task 5: Daily Routine Orchestrator & Desktop UI Activation (`daily/runner.py`, `ui/app.py`, `test_ui.py`)

**Files:**
- Create: `src/muvluv_assist/daily/__init__.py`
- Create: `src/muvluv_assist/daily/runner.py`
- Modify: `src/muvluv_assist/ui/app.py`
- Modify: `pyproject.toml`, `src/muvluv_assist/__init__.py` (bump version `2.7.0`)
- Test: `tests/test_daily.py`, `tests/test_ui.py`

**Interfaces:**
- Consumes: `ExtracurricularRunner`, `SimulationRunner`, `ExercisesRunner`, `MazeRunner`, `AppConfig`, `DirectBridgeInputController.get_state`
- Produces:
  - `DailyRoutineRunner(cfg: AppConfig, window_ctrl, input_ctrl, ocr: OcrEngine, logger: AssistLogger, *, hotkey_checker=None, sleep_fn=time.sleep, monotonic_fn=time.monotonic)` with `run(*, max_steps_per_phase: int | None = None) -> dict[str, Any]`
  - Updated `MazeWorker(..., mode="daily" | "extracurricular" | "exercises" | "simulation" | "maze")` in `src/muvluv_assist/ui/app.py`
  - Activated `"Main"` tab (Extracurricular + Idle Mining + Daily Routine checkboxes + Refresh MemoryDB Status card) and `"Exercises"` tab (Difficulty, Auto Formation, Equip Memory, Auto Skip Combat, Stop on 0 daily tries, Max Defeat Retries)

- [ ] **Step 1: Write failing tests in `tests/test_daily.py` and `tests/test_ui.py`**

- In `tests/test_daily.py`: verify `DailyRoutineRunner` executes enabled phases in order (`Extracurricular` → `Idle Mining` → `Simulation` → `Exercises` → `Maze Dive`), halts immediately when `F9` / stop is triggered during phase 1, and skips unchecked phases.
- In `tests/test_ui.py`: verify `MainWindow` exposes active `"Exercises"` tab (no longer in placeholder style), `"Main"` tab widgets (`daily_run_extracurricular`, `daily_run_idle`, `daily_run_sim`, `daily_run_exercises`, `daily_run_maze`, `extra_collect_all_check`, `extra_do_all_check`, `extra_idle_collect_check`, `main_status_lbl`, `refresh_main_status_btn`), `"Start Daily Routine"` / `"Start Exercises"` labels on tab switch, and `load_from_config` / `to_config` round-trip.

- [ ] **Step 2: Run tests to verify failure**

Run: `python -m pytest tests/test_daily.py tests/test_ui.py -v -W error`
Expected: FAIL.

- [ ] **Step 3: Implement `DailyRoutineRunner` and activate `"Main"` & `"Exercises"` tabs in `src/muvluv_assist/ui/app.py`**

Update `MazeWorker`, `_build_main_page()`, `_build_exercises_page()`, `_update_start_button_for_tab()`, `start_runner()`, `load_from_config()`, `to_config()`, and non-blocking `GET /state` summary refresh. Bump package version to `2.7.0`.

- [ ] **Step 4: Run full test verification & commit**

Run: `python -m pytest tests/test_config_and_logging.py tests/test_states.py tests/test_activities.py tests/test_exercises.py tests/test_daily.py tests/test_simulation.py tests/test_ui.py -v -W error`
Expected: PASS cleanly with 0 failures and 0 warnings.
Commit `src/muvluv_assist/daily/__init__.py`, `src/muvluv_assist/daily/runner.py`, `src/muvluv_assist/ui/app.py`, `pyproject.toml`, `src/muvluv_assist/__init__.py`, `tests/test_daily.py`, and `tests/test_ui.py`.
