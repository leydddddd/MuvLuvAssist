# Extracurricular Activities, Exercises & Daily Routine Orchestrator Design Spec

**Date:** 2026-12-03
**Target Version:** `v2.7.0`
**Scope:** Activate the `"Main"` tab (**Extracurricular + Idle Mining** & **Daily Routine Sequencer**) and `"Exercises"` tab (**SchoolTacticalExercise**) in `MuvLuvAssist`, backed by MemoryDB live telemetry, unified Unity UI Navigation Graph nodes, and OCR/color fallbacks.

---

## 1. Architecture Overview

Three capabilities share a single hybrid perception pipeline (`MemoryDB` `/state` + `GET /ui` navigation graph + OCR/color fallback) and existing `DirectBridgeInputController` / `GameWindowController` / `AssistLogger` abstractions:

1. **Extracurricular Activities (`VolunteerWindow`) & Idle Activity (`IdleActivityWindow`):**
   - **Extracurricular:** Navigate Footer `QuestButton` → `QuestTop` `Mining` (`GameUi/QuestTop/Container/Mining/Mining`) → `VolunteerWindow`. Claim finished assignments via `Collect All` (`Ok Button Variant`), open `VolunteerBulkActivityWindow` via `Do All` (`Custom First Button`), confirm with `OK`, then `Close`. Never click paid refresh (`Scale Button Variant Update`) unless `allow_gem_refresh=True`.
   - **Idle Mining:** Navigate Footer `HomeButton` → `IdleActivityButton Variant` → `IdleActivityWindow`. Click `Collect` (`Receive Button Variant`), dismiss any `RewardModalWindow` `"Info"`/`"OK"`, then `Close`. Never click gem `TimeSaving Button Variant` unless `allow_gem_time_saving=True`.

2. **Exercises (`SchoolTacticalExercise` / `TacticExercises`):**
   - Navigate Footer `QuestButton` → `QuestTop` `TacticExercises` (`GameUi/QuestTop/Container/TacticExercises/TacticExercises`) → `SchoolTacticalExerciseComponent`.
   - Use MemoryDB (`exercises.attempts_left`, `exercises.best_damage`, `exercises.first_difficult_sequence`) and UI Graph (`exercises_ready`, `exercises_right_arrow`, `exercises_exchange`).
   - Stop cleanly when `attempts_left == 0` (if `stop_on_zero_attempts=True`). Click `Ready` → `QuestPreparation` (`AutoPartyWindow` + `Auto`/`Winning Form.`/`Deploy`) → `COMBAT` (`POST /battle/skip` when `bypass_skip_lock=True`, else `Skip Button`) → `VICTORY` / `DEFEAT` (`Next` or `Home`, respecting `max_defeat_retries` and `max_runs`).

3. **Daily Routine Sequencer (`Main` tab orchestrator):**
   - Executes enabled stages sequentially in order:
     1. Extracurricular Activities (`Collect All` + `Do All`)
     2. Idle Mining Collect
     3. Battle Simulation (`SimulationRunner`, e.g., `daily_then_all`)
     4. Exercises (`ExercisesRunner`)
     5. Optional Maze Dive (`MazeRunner`)
   - Exposes a live **MemoryDB Daily Status** summary panel in the `"Main"` tab using `GET /state` (`extracurricular`, `mining`, `simulation`, `exercises`).

---

## 2. Global Constraints

- **Python & Dependencies:** Python `>=3.14`; PySide6 desktop UI; `pytest` with `-W error`.
- **Canonical Resolution:** `1920x1013` with proportional scaling for external Win32 modes; live Unity coordinates preferred when `GET /ui` returns matching buttons.
- **Gem Safety:** Paid actions (`Scale Button Variant Update` cost `100` in `VolunteerWindow`; `TimeSaving Button Variant` cost `50` in `IdleActivityWindow`) are strictly forbidden by default (`allow_gem_refresh=False`, `allow_gem_time_saving=False`).
- **Source Tagging:** Every action logs its source (`[MemoryDB]`, `[UI]`, `[OCR]`, or compound `[MemoryDB/UI]`, `[OCR/UI]`).
- **Local-only Plugin Hygiene:** `bridge_plugin/` and `re_dump/` remain `.gitignore`d scratch/local-only artifacts and are never staged or committed to Git. `GET /state` additions in Python must gracefully fall back when running against an older DLL without the new keys.
- **Code Reuse & Modularity:** Reuse `resolve_ui_graph`, `make_win32_hotkey_checker`, `resolve_hotkey_vk`, and `AssistLogger`. Keep runners clean, small, and single-purpose under `src/muvluv_assist/activities/`, `src/muvluv_assist/exercises/`, and `src/muvluv_assist/daily/`.
