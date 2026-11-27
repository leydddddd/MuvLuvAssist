# Muv-Luv Girls Garden X Maze Dive Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a background-capable Windows game assistant in Python 3.14 that automates repeatable Maze Dive runs (`Start Area` -> `Explore` -> route/combat/`SKIP`/relics/events/shop -> `Tune-up` mandatory priority spending -> promo dismissal) with AALC-style status logging.

**Architecture:** Modular CLI application under `src/muvluv_assist/` pairing a Win32 `PrintWindow(flag=3)` + startup window-wake + `fg_flash` `SendInput` backend (`win32/`) with an OpenCV + cropped `RapidOCR` perception layer (`vision/`) driving a finite state machine and post-run `Tune-up` priority spender (`maze/`). All coordinates are canonicalized to `1920x1013` client pixels and scaled dynamically, with an offline `pytest` replay suite against `explore_captures/run_20261127_083507/` before any live click.

**Tech Stack:** Python 3.14, `ctypes` (Win32 API), `pillow`, `numpy`, `opencv-python`, `rapidocr`, `onnxruntime`, `PyYAML`, `rich`, `pytest`.

**Spec:** [docs/superpowers/specs/2026-11-27-maze-dive-assistant-design.md](../../specs/2026-11-27-maze-dive-assistant-design.md)

## Global Constraints

- Python version: `>=3.14` (`python` on PATH is Python 3.14.0). Required libraries: `pillow`, `numpy`, `opencv-python`, `rapidocr`, `onnxruntime`, `PyYAML`, `rich`, `pytest` (no `PySide6`).
- Target process & window class: `muv_luv_girlsgardenx_cl.exe`, `UnityWndClass`, title `MUV-LUV GIRLS GARDEN X`.
- Canonical client resolution: `1920x1013`; every ROI and click target scales proportionally by `(client_w / 1920, client_h / 1013)` when window size differs.
- Background capture & wake: `user32.PrintWindow(hwnd, hdc_mem, 3)`; if `IsIconic(hwnd)` or frame is black at startup, wake once (`ShowWindow(SW_SHOWNOACTIVATE)` -> brief foreground fallback if black), verify non-black frame, restore `prev_fg` & push behind active windows without re-minimizing.
- Background click: `fg_flash` (`AttachThreadInput` + `SetForegroundWindow` + `SendInput` down/up + restore `cursor_pos` and `prev_fg`), minimum click cooldown `>= 0.5s`, poll interval `~0.7s`, hotkeys `F8` pause/resume and `F9`/`Ctrl+C` stop.
- Logging: live `rich` status header + rolling `[INFO]` `logs/status.log` + rotating `logs/debug.log` + `logs/stalls/` PNG dumps on stalls; all files UTF-8.
- Existing `spike_explore.py`, `spike_background_test.ps1`, `spike_captures/`, and `explore_captures/` remain untouched for fixture testing.

## Review Focus

1. **Minimized (`IsIconic`) or black-frame capture at startup (`Task 2`)**: Assistant wakes minimized/unrendered window, retries until non-black frame arrives (or raises clear error on timeout), and always restores `prev_fg`/cursor even if wake fails.
2. **Non-`1920x1013` window resolution scaling & out-of-bounds crop safety (`Task 3`)**: Scaled points and boxes remain clamped inside `[0, client_w)` and `[0, client_h)` and never raise empty-crop OpenCV errors.
3. **Transition fades & white victory flashes (`frame_0167`, `frame_0387`) (`Task 4`)**: Semi-transparent fades (`Suspend` overlay) and all-white flashes return `ScreenState.TRANSITION` instead of triggering spurious clicks.
4. **`Tune-up` Multiplier cycling & `Not enough materials` / `LvMAX` / `Today's Limit` spillover (`Task 6`)**: Bounded cycle clicks prevent infinite `Multiplier` loops; `step_down_to_x1` drops from batch mode to `x1` when remaining Ore affords `x1`; `LvMAX` / `Stock: 0` / `Today's Limit: 0/Y` spill into the next `priority_queue` entry cleanly.
5. **Dynamic `SELECT ROUTE` column alignment & lobby promo overlays (`Task 5`, `Task 7`)**: `▼SELECT▼` active column shifts horizontally across `1/5..4/5` and `1/10..9/10`, and `Flash Relay Sale` / `Purchased` overlays (`frame_0430`/`0431`) can cover the Lobby; both are detected dynamically and verified against real PNG fixtures.

---

### Task 1: Project Scaffolding, Dependencies, Configuration & Dual Logger

**Files:**
- Create: `requirements.txt`
- Create: `pyproject.toml`
- Create: `.gitignore`
- Create: `config.yaml`
- Create: `src/muvluv_assist/__init__.py`
- Create: `src/muvluv_assist/config.py`
- Create: `src/muvluv_assist/logging_setup.py`
- Test: `tests/test_config_and_logging.py`

**Interfaces:**
- Produces:
  - `WindowConfig`, `StartAreaConfig`, `CombatConfig`, `RouteConfig`, `ShopConfig`, `EventConfig`, `SupportConfig`, `TuneUpRule`, `TuneUpConfig`, `AppConfig` dataclasses in `src/muvluv_assist/config.py`
  - `load_config(path: Path) -> AppConfig` in `src/muvluv_assist/config.py`
  - `AssistLogger` (`__init__(log_dir: Path, verbose: bool = False)`, `status(msg: str)`, `debug(msg: str)`, `update_panel(run_num: int, area: str, progress: str, ore: str, state: str, paused: bool)`, `save_stall_frame(rgb_image: Image.Image, tag: str) -> Path`, `close()`) in `src/muvluv_assist/logging_setup.py`

- [ ] **Step 1: Initialize git, `.gitignore`, `pyproject.toml`, `requirements.txt`, and install runtime dependencies**

Initialize git in `d:\Games and Apps\Coding\MuvLuvAssist` (ignore `.pytest_cache/`, `__pycache__/`, `logs/`, `spike_captures/`, `explore_captures/`, `*.pyc`), configure `pyproject.toml` so `pytest` puts `src` on `pythonpath`, and create `requirements.txt` with `pillow`, `numpy`, `opencv-python`, `rapidocr`, `onnxruntime`, `PyYAML`, `rich`, `pytest`.

Run: `git init; pip install -r requirements.txt`
Expected: `opencv-python`, `rapidocr`, `onnxruntime`, `numpy` install cleanly with exit code 0.

- [ ] **Step 2: Write default `config.yaml`**

Populate all config sections (`window`, `start_area`, `combat`, `route`, `relic`, `shop`, `event`, `support`, `tune_up`, `runner`) using spec defaults (`process_name: muv_luv_girlsgardenx_cl.exe`, `screenshot_interval_sec: 0.7`, `click_cooldown_sec: 0.6`, `pause_hotkey: F8`, `stop_hotkey: F9`, `stall_timeout_sec: 60.0`).

- [ ] **Step 3: Write failing tests in `tests/test_config_and_logging.py`**

```python
from pathlib import Path
from PIL import Image
import pytest
from muvluv_assist.config import AppConfig, load_config
from muvluv_assist.logging_setup import AssistLogger

def test_load_default_config():
    cfg = load_config(Path("config.yaml"))
    assert cfg.window.process_name == "muv_luv_girlsgardenx_cl.exe"
    assert cfg.window.canonical_size == (1920, 1013)
    assert cfg.combat.auto_skip is True
    assert cfg.tune_up.spend_mode in ("single", "multiple", "maximal")
    assert len(cfg.tune_up.priority_queue) >= 1

def test_load_config_rejects_invalid_spend_mode(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("tune_up:\n  spend_mode: bogus\n", encoding="utf-8")
    with pytest.raises(ValueError, match="spend_mode"):
        load_config(bad)

def test_status_logger_separates_info_and_debug_and_saves_stall(tmp_path):
    logger = AssistLogger(log_dir=tmp_path)
    logger.status("[Run #1 | Area 023] Route -> Choosing BATTLE")
    logger.debug("OCR raw roi=(0,0,10,10) text=foo")
    stall = logger.save_stall_frame(Image.new("RGB", (32, 32), (10, 20, 30)), "unknown")
    logger.close()
    status_txt = (tmp_path / "status.log").read_text(encoding="utf-8")
    debug_txt = (tmp_path / "debug.log").read_text(encoding="utf-8")
    assert "Choosing BATTLE" in status_txt
    assert "OCR raw roi" not in status_txt
    assert "OCR raw roi" in debug_txt
    assert stall.exists() and stall.parent.name == "stalls"
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `pytest tests/test_config_and_logging.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'muvluv_assist'`.

- [ ] **Step 5: Implement `config.py` and `logging_setup.py`**

Implement dataclass defaults with deep YAML merge over defaults + explicit validation (`spend_mode in ("single", "multiple", "maximal")`, `start_area.mode in ("current", "fixed")`, `click_cooldown_sec >= 0.5`). In `logging_setup.py`, configure UTF-8 `status.log` (`FileHandler`), rotating `debug.log` (`RotatingFileHandler`, 5MB x 5), `rich.console.Console` live status output, and `stalls/<timestamp>_<tag>.png` saver.

- [ ] **Step 6: Run tests and commit**

Run: `pytest tests/test_config_and_logging.py -v`
Expected: 3 passed.

```bash
git add .gitignore pyproject.toml requirements.txt config.yaml src/muvluv_assist/__init__.py src/muvluv_assist/config.py src/muvluv_assist/logging_setup.py tests/test_config_and_logging.py
git commit -m "feat: add project config schema and dual status/debug logger"
```

---

### Task 2: Win32 Window Lifecycle, PrintWindow Capture & `fg_flash` Input

**Files:**
- Create: `src/muvluv_assist/win32/__init__.py`
- Create: `src/muvluv_assist/win32/window.py`
- Create: `src/muvluv_assist/win32/input.py`
- Test: `tests/test_win32_window.py`
- Test: `tests/test_win32_input.py`

**Interfaces:**
- Consumes: `WindowConfig` from `muvluv_assist.config`
- Produces:
  - `WindowInfo(hwnd: int, pid: int, title: str, iconic: bool, foreground: bool, client_size: tuple[int, int])`
  - `Win32Api` protocol/adapter wrapping `EnumWindows`, `IsIconic`, `ShowWindow`, `GetForegroundWindow`, `SetForegroundWindow`, `SetWindowPos`, `GetClientRect`, `ClientToScreen`, `GetCursorPos`, `SetCursorPos`, `AttachThreadInput`, `SendInput`, `PrintWindow`
  - `GameWindowController(cfg: WindowConfig, api: Win32Api | None = None)`: `find_window() -> WindowInfo | None`, `wake_and_send_back(max_attempts: int = 3) -> Image.Image`, `capture_rgb(hwnd: int) -> Image.Image | None`
  - `InputController` protocol (`click_client(hwnd: int, canonical_xy: tuple[int, int], client_size: tuple[int, int]) -> bool`)
  - `FgFlashInputController(cooldown_sec: float, mouse_down_ms: int, api: Win32Api | None = None)`
  - `DryRunInputController(logger: AssistLogger)`

- [ ] **Step 1: Write failing tests in `tests/test_win32_window.py` and `tests/test_win32_input.py` (including Review Focus #1)**

```python
# tests/test_win32_window.py
from PIL import Image
import pytest
from muvluv_assist.config import WindowConfig
from muvluv_assist.win32.window import GameWindowController, WindowInfo

def test_wake_restores_iconic_window_verifies_nonblack_and_returns_behind(monkeypatch):
    calls = []
    frames = iter([
        Image.new("RGB", (64, 64), (0, 0, 0)),       # initial black frame
        Image.new("RGB", (64, 64), (120, 140, 160)), # awake non-black frame
    ])
    class FakeApi:
        def find_target(self, proc, title):
            return WindowInfo(hwnd=101, pid=3960, title=title, iconic=True, foreground=False, client_size=(1920, 1013))
        def get_foreground(self): return 202
        def show_window(self, hwnd, cmd): calls.append(("show", hwnd, cmd))
        def set_foreground(self, hwnd): calls.append(("fg", hwnd))
        def set_window_bottom(self, hwnd): calls.append(("bottom", hwnd))
        def capture_printwindow(self, hwnd): return next(frames)
    ctrl = GameWindowController(WindowConfig(), api=FakeApi())
    img = ctrl.wake_and_send_back(max_attempts=3)
    assert img.size == (64, 64)
    assert ("show", 101, 4) in calls  # SW_SHOWNOACTIVATE or SW_RESTORE
    assert ("fg", 202) in calls       # restored previous foreground window
    assert ("bottom", 101) in calls   # sent game back behind active windows

def test_wake_raises_and_restores_foreground_when_frames_stay_black():
    calls = []
    class AlwaysBlackApi:
        def find_target(self, proc, title):
            return WindowInfo(hwnd=101, pid=3960, title=title, iconic=False, foreground=False, client_size=(1920, 1013))
        def get_foreground(self): return 202
        def show_window(self, hwnd, cmd): calls.append(("show", hwnd, cmd))
        def set_foreground(self, hwnd): calls.append(("fg", hwnd))
        def set_window_bottom(self, hwnd): calls.append(("bottom", hwnd))
        def capture_printwindow(self, hwnd): return Image.new("RGB", (64, 64), (0, 0, 0))
    ctrl = GameWindowController(WindowConfig(), api=AlwaysBlackApi())
    with pytest.raises(RuntimeError, match="non-black"):
        ctrl.wake_and_send_back(max_attempts=2)
    assert ("fg", 202) in calls

# tests/test_win32_input.py
from muvluv_assist.win32.input import FgFlashInputController, DryRunInputController

def test_fg_flash_restores_foreground_and_cursor_even_when_sendinput_fails():
    calls = []
    class ErrApi:
        def get_foreground(self): return 202
        def get_cursor_pos(self): return (50, 60)
        def client_to_screen(self, hwnd, xy): return (xy[0] + 10, xy[1] + 20)
        def attach_set_foreground(self, hwnd): calls.append(("fg", hwnd))
        def restore_foreground(self, hwnd): calls.append(("restore_fg", hwnd))
        def set_cursor_pos(self, xy): calls.append(("cursor", xy))
        def send_left_click(self, down_ms): raise OSError("SendInput blocked")
    ctrl = FgFlashInputController(cooldown_sec=0.0, mouse_down_ms=30, api=ErrApi())
    with pytest.raises(OSError):
        ctrl.click_client(101, (960, 506), (1920, 1013))
    assert ("cursor", (50, 60)) in calls
    assert ("restore_fg", 202) in calls

def test_fg_flash_scales_canonical_coordinates_and_enforces_cooldown(monkeypatch):
    sent = []
    class OkApi:
        def get_foreground(self): return 202
        def get_cursor_pos(self): return (1, 2)
        def client_to_screen(self, hwnd, xy): sent.append(xy); return xy
        def attach_set_foreground(self, hwnd): pass
        def restore_foreground(self, hwnd): pass
        def set_cursor_pos(self, xy): pass
        def send_left_click(self, down_ms): pass
    t = [100.0]
    monkeypatch.setattr("time.monotonic", lambda: t[0])
    ctrl = FgFlashInputController(cooldown_sec=0.6, mouse_down_ms=30, api=OkApi())
    assert ctrl.click_client(101, (960, 506), (1280, 675)) is True
    assert sent[0] == (640, 337)
    assert ctrl.click_client(101, (960, 506), (1280, 675)) is False
    t[0] = 100.7
    assert ctrl.click_client(101, (960, 506), (1280, 675)) is True
```

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_win32_window.py tests/test_win32_input.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `win32/window.py` and `win32/input.py`**

Use clean Win32 `ctypes` bindings (`PrintWindow` with `PW_CLIENTONLY | PW_RENDERFULLCONTENT = 3`, `SetProcessDPIAware()`, `EnumWindows` PID matching via `CreateToolhelp32Snapshot`, `SW_RESTORE`/`SW_SHOWNOACTIVATE`, `SetWindowPos(..., HWND_BOTTOM, ..., SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)`). In `wake_and_send_back`, sample downscaled image luminance (`mean > 5.0`) so pure-black frames trigger a wake retry, and put `restore_foreground(prev_fg)` + `set_cursor_pos` in `try/finally` blocks.

- [ ] **Step 4: Run tests and commit**

Run: `pytest tests/test_win32_window.py tests/test_win32_input.py -v`
Expected: All passed.

```bash
git add src/muvluv_assist/win32 tests/test_win32_window.py tests/test_win32_input.py
git commit -m "feat: add Win32 PrintWindow capture, startup wake, and fg_flash input"
```

---

### Task 3: Canonical ROI Map (`1920x1013`), Color/Button Checks & Transition Guard

**Files:**
- Create: `src/muvluv_assist/vision/__init__.py`
- Create: `src/muvluv_assist/vision/roi.py`
- Create: `src/muvluv_assist/vision/matcher.py`
- Test: `tests/test_vision_roi.py`
- Test: `tests/test_vision_matcher.py`

**Interfaces:**
- Consumes: nothing outside stdlib + `numpy` + `cv2` + `PIL.Image`
- Produces:
  - `CANONICAL_SIZE = (1920, 1013)`
  - `Box(x1: int, y1: int, x2: int, y2: int)` dataclass with `.center -> tuple[int, int]`
  - Canonical ROIs & points (`HEADER_TITLE_BOX`, `TOP_LEFT_BADGE_BOX`, `PROGRESS_BOX`, `ORE_PILL_BOX`, `START_AREA_DIGITS_BOX`, `BOTTOM_RIGHT_CTA_BOX`, `COMBAT_SKIP_BOX`, `PROMO_CLOSE_X`, `PROMO_OK_CENTER`, `BOTTOM_NAV_QUEST_PT`, `QUEST_MAZE_DIVE_PT`, `LOBBY_ARROW_LEFT_PT`, `LOBBY_ARROW_RIGHT_PT`, `LOBBY_PREPARE_PT`, `PREP_EXPLORE_PT`, `RELIC_CARD_BOXES`, `ROUTE_BAND_Y`, `ROUTE_SELECT_BTN_PT`, `EVENT_CHOICE_BOXES`, `SHOP_CARD_BOXES`, `TUNEUP_TAB_PTS`, `TUNEUP_SUBTAB_PTS`, `TUNEUP_MULT_TEXT_BOX`, `TUNEUP_MULT_CYCLE_PT`, `TUNEUP_DAILY_LIMIT_BOX`, `TUNEUP_CARD_SLOTS`)
  - `scale_point(xy: tuple[int, int], size: tuple[int, int]) -> tuple[int, int]`
  - `scale_box(box: Box, size: tuple[int, int]) -> Box`
  - `crop_canonical(bgr: np.ndarray, box: Box) -> np.ndarray`
  - `pil_to_bgr(img: Image.Image) -> np.ndarray`
  - `classify_button_color(bgr: np.ndarray, box: Box) -> Literal["pink", "orange", "cyan", "white", "disabled", "other"]`
  - `has_pink_cta_bottom_right(bgr: np.ndarray) -> bool`
  - `has_skip_button(bgr: np.ndarray) -> bool`
  - `has_close_x_top_right(bgr: np.ndarray) -> bool`
  - `is_transition_frame(bgr: np.ndarray, prev_bgr: np.ndarray | None = None) -> bool`

- [ ] **Step 1: Write failing tests in `tests/test_vision_roi.py` and `tests/test_vision_matcher.py` (including Review Focus #2)**

Include scaling clamping tests at `(1280, 675)` and `(800, 422)`, `crop_canonical` on smaller synthetic images guaranteeing non-empty slices, and pixel-color assertions against real fixture PNGs (`frame_0093` `SKIP`, `frame_0217` pink `Power-up` + orange `LvMAX`, `frame_0425` cyan `Not enough materials`, `frame_0118` white `Done` + disabled `Purchase`, `frame_0430` top-right `X`, `frame_0387` white transition flash).

Run: `pytest tests/test_vision_roi.py tests/test_vision_matcher.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 2: Implement `vision/roi.py` and `vision/matcher.py`**

Encode measured `1920x1013` ROIs accurately (`BOTTOM_RIGHT_CTA_BOX=(1530, 800, 1845, 985)`, `COMBAT_SKIP_BOX=(1715, 65, 1890, 128)`, `PROMO_CLOSE_X=(1805, 65)`, `LOBBY_ARROW_LEFT_PT=(990, 355)`, `LOBBY_ARROW_RIGHT_PT=(1825, 355)`, `TUNEUP_MULT_TEXT_BOX=(1640, 148, 1790, 198)`, `TUNEUP_MULT_CYCLE_PT=(1805, 175)`, etc.). Implement HSV/RGB ratio color classifiers (distinguishing `pink`, `orange`, `cyan` ~`G>135,B>150,R<35` on `Tune-up`, `white` `Done`/`Leave`, and dark maroon `disabled` `Purchase` buttons) and transition/flash detector (all-white flash `mean > 242` or faint washed contrast signature like `frame_0167`).

- [ ] **Step 3: Run tests and commit**

Run: `pytest tests/test_vision_roi.py tests/test_vision_matcher.py -v`
Expected: All passed.

```bash
git add src/muvluv_assist/vision tests/test_vision_roi.py tests/test_vision_matcher.py
git commit -m "feat: add canonical 1920x1013 ROIs, color button checks, and transition guard"
```

---

### Task 4: Cropped `RapidOCR` Wrapper & Screen State Classifier

**Files:**
- Create: `src/muvluv_assist/vision/ocr.py`
- Create: `src/muvluv_assist/maze/__init__.py`
- Create: `src/muvluv_assist/maze/states.py`
- Test: `tests/test_states.py`

**Interfaces:**
- Consumes: `vision.roi`, `vision.matcher`
- Produces:
  - `OcrLine(text: str, score: float, box: Box)`
  - `OcrEngine`: `read_lines(bgr_crop: np.ndarray, enhance: bool = True) -> list[OcrLine]`, `read_text(bgr_crop: np.ndarray, enhance: bool = True) -> str`, `read_int(bgr_crop: np.ndarray) -> int | None`
  - `ScreenState(str, Enum)`: `PROMO_POPUP`, `OUTSIDE_MAZE`, `LOBBY`, `QUEST_PREP`, `COMBAT`, `VICTORY`, `DEFEAT`, `SELECT_RELIC`, `SELECT_ROUTE`, `EVENT`, `REST`, `SHOP`, `SUPPORT_TYPE`, `SUPPORT_LIST`, `SELECT_HELPER`, `SEARCH_RESULTS`, `TUNE_UP`, `TRANSITION`, `UNKNOWN`
  - `ScreenObservation(state: ScreenState, area: int | None, progress: str | None, ore: int | None, header_text: str)`
  - `classify_screen(bgr: np.ndarray, ocr: OcrEngine, prev_bgr: np.ndarray | None = None) -> ScreenObservation`

- [ ] **Step 1: Write failing tests in `tests/test_states.py` (including Review Focus #3 and real PNG fixture replay)**

Test `OcrEngine` & `classify_screen` directly against real frames in `explore_captures/run_20261127_083507/` (skip cleanly with clear reason only if local `explore_captures/` folder is absent, plus always run a synthetic `DEFEAT` fixture test):
- `frame_0001_083508_041.png`, `frame_0003_083513_712.png` -> `OUTSIDE_MAZE`
- `frame_0007_083516_611.png` -> `LOBBY`, `area == 20`
- `frame_0009_083521_809.png` -> `QUEST_PREP`
- `frame_0093_083639_379.png` -> `COMBAT`
- `frame_0032_083541_586.png` -> `VICTORY`
- `frame_0034_083543_556.png` -> `SELECT_RELIC`
- `frame_0063_083610_757.png` -> `SELECT_ROUTE`, `progress == "2/5"`
- `frame_0240_083910_701.png` -> `EVENT`
- `frame_0189_083820_830.png` -> `REST`
- `frame_0292_084007_847.png` -> `SHOP`, `ore == 209`
- `frame_0280_083948_773.png`, `frame_0281_083953_274.png`, `frame_0283_083959_178.png` -> `SUPPORT_TYPE`, `SUPPORT_LIST`, `SELECT_HELPER`
- `frame_0116_083659_704.png` -> `SEARCH_RESULTS`, `ore == 296`
- `frame_0118_083701_419.png` -> `TUNE_UP`, `ore == 296`
- `frame_0430_084215_109.png`, `frame_0431_084216_344.png` -> `PROMO_POPUP`
- `frame_0167_083759_947.png`, `frame_0387_084140_113.png` -> `TRANSITION`
- Synthetic dark banner with `"DEFEAT"` / `"Failed"` -> `DEFEAT`

Run: `pytest tests/test_states.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 2: Implement `vision/ocr.py` and `maze/states.py`**

Wrap `rapidocr.RapidOCR` lazily (`_engine` singleton, CPU ONNX), upscale tiny crops (<40px height) 2x + optional `cv2.createCLAHE`, parse integers/ratios (`\d+`, `\d+/\d+`). In `classify_screen`, check `is_transition_frame` first, then promo modals (`PROMO_POPUP` via `"Flash Relay"` / `"Purchased"` + close `X` or center `OK`), then top-left/top-center titles + signature widgets (`Select Helper`, `Tune-up`, `Quest Preparation`, `Maze Dive`, `TRANSMISSION`, `Select type for Support` / `Join`, `SELECT RELIC`, `SELECT ROUTE`, `SEARCH RESULTS`, `VICTORY` + pink `Next`, `COMBAT` `TURN`/`SKIP`, split `EVENT`/`REST`, `DEFEAT` keywords, `OUTSIDE_MAZE`). Cache per-frame header/badge OCR results inside `classify_screen` so each frame needs only ~2–4 tiny OCR crops (~25–60ms total).

- [ ] **Step 3: Run tests and commit**

Run: `pytest tests/test_states.py -v`
Expected: All passed.

```bash
git add src/muvluv_assist/vision/ocr.py src/muvluv_assist/maze tests/test_states.py
git commit -m "feat: add cropped RapidOCR wrapper and Maze Dive screen classifier"
```

---

### Task 5: Dynamic Route (`▼SELECT▼` Column), Relic, Event, Shop & Support Policies

**Files:**
- Create: `src/muvluv_assist/maze/policies.py`
- Test: `tests/test_policies.py`

**Interfaces:**
- Consumes: `AppConfig`, `vision.roi`, `vision.matcher`, `vision.ocr.OcrEngine`, `maze.states.ScreenState`
- Produces:
  - `RouteNode(node_type: str, center_xy: tuple[int, int], box: Box, is_selected: bool)`
  - `find_active_route_column(bgr: np.ndarray) -> tuple[int, int]`
  - `detect_route_nodes(bgr: np.ndarray, ocr: OcrEngine) -> list[RouteNode]`
  - `read_lowest_squad_hp(bgr: np.ndarray, ocr: OcrEngine) -> int`
  - `choose_route_node(nodes: list[RouteNode], min_hp_pct: int, cfg: RouteConfig) -> RouteNode | None`
  - `choose_relic_card(bgr: np.ndarray, ocr: OcrEngine, relic_priority: list[str]) -> tuple[tuple[int, int], str]`
  - `choose_event_action(bgr: np.ndarray, ocr: OcrEngine, cfg: EventConfig) -> tuple[tuple[int, int], str]`
  - `choose_shop_action(bgr: np.ndarray, ocr: OcrEngine, ore: int | None, cfg: ShopConfig) -> tuple[tuple[int, int] | None, str]`
  - `choose_support_action(state: ScreenState, bgr: np.ndarray, ocr: OcrEngine, cfg: SupportConfig) -> tuple[tuple[int, int], str]`

- [ ] **Step 1: Write failing tests in `tests/test_policies.py` (including Review Focus #5 multi-column route detection)**

Verify against real PNG fixtures:
- `find_active_route_column` finds left-middle column (`center ~ 680`) on `frame_0063`, `frame_0141`, `frame_0194`, `frame_0316` and right-middle column (`center ~ 1110`) on `frame_0102`.
- `detect_route_nodes` on `frame_0194` extracts `BATTLE`, `REST`, `BATTLE`; when `min_hp_pct = 24` (`< rest_hp_threshold=60`), `choose_route_node` selects `REST`.
- `detect_route_nodes` on `frame_0316` extracts `BATTLE`, `BATTLE`, `SHOP`; with `priority: ["SHOP", "REST", "EVENT", "BATTLE"]`, selects `SHOP`.
- `choose_relic_card` on `frame_0034` picks matching keyword (`"Double Strike"` when prioritized; falls back to card 1 otherwise).
- `choose_event_action` chooses `Take Ore` vs `Escape` on `frame_0240`, and `(1720, 935)` `Next` on `frame_0243`.
- `choose_shop_action` picks priority relic `Vital Core` / `Life Core` or discounted relic on `frame_0292` when `ore >= cost + min_ore_keep`, and returns `Leave` `(1760, 930)` when disabled or out of budget.

Run: `pytest tests/test_policies.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 2: Implement `maze/policies.py`**

For `find_active_route_column`, scan the `y=85..140` header strip for the white `"▼SELECT▼"` banner / vertical bright-blue glow column `x=350..1320`, then scan vertical card slots (`y=150..760`) inside that `[x_min, x_max]` band and OCR each card's top label badge (`BATTLE`, `RISKY_BATTLE`, `EVENT`, `REST`, `SHOP`, `SUPPORT`, `BOSS_BATTLE`) plus check whether the `SELECT` blue oval pill sits inside that card. Parse Relic titles (`y=190..265`) + body (`y=420..650`), Event choice rows (`(1360, 625)` / `(1360, 750)`) vs bottom-right pink `Next`, and Shop 2x3 rows (`Purchase` pink buttons + price text + `%OFF`).

- [ ] **Step 3: Run tests and commit**

Run: `pytest tests/test_policies.py -v`
Expected: All passed.

```bash
git add src/muvluv_assist/maze/policies.py tests/test_policies.py
git commit -m "feat: add dynamic route column detector and relic/event/shop/support policies"
```

---

### Task 6: Mandatory Post-Maze `Tune-up` Priority Spender (`Multiple`/`Max`, `LvMAX` & Limit Spillover)

**Files:**
- Create: `src/muvluv_assist/maze/tuneup.py`
- Test: `tests/test_tuneup.py`

**Interfaces:**
- Consumes: `TuneUpConfig`, `TuneUpRule`, `vision.roi`, `vision.matcher`, `vision.ocr.OcrEngine`, `win32.input.InputController`, `logging_setup.AssistLogger`
- Produces:
  - `TuneUpCard(title: str, level_text: str, button_state: Literal["action", "lvmax", "not_enough", "disabled"], button_xy: tuple[int, int], cost: int | None)`
  - `TuneUpSpender(cfg: TuneUpConfig, ocr: OcrEngine, input_ctrl: InputController, logger: AssistLogger)`
    - `read_ore(bgr: np.ndarray) -> int | None`
    - `read_multiplier(bgr: np.ndarray) -> str`
    - `read_daily_limit(bgr: np.ndarray) -> tuple[int, int] | None`
    - `inspect_cards(bgr: np.ndarray) -> list[TuneUpCard]`
    - `ensure_multiplier(target_label: str, hwnd: int, client_size: tuple[int, int], capture_fn: Callable[[], np.ndarray | None], max_cycles: int = 6) -> bool`
    - `run_spend_session(hwnd: int, client_size: tuple[int, int], capture_fn: Callable[[], np.ndarray | None]) -> int` (returns final remaining Ore or `-1` on capture failure; always finishes by clicking `Done` `(1755, 931)` when queue completes or Ore hits 0)

- [ ] **Step 1: Write failing tests in `tests/test_tuneup.py` (including Review Focus #4)**

1. Real PNG checks:
   - `frame_0118` (`Daily`): `read_ore == 296`, `read_daily_limit == (0, 10)`, `inspect_cards` returns 6 items all `disabled`.
   - `frame_0217` (`Mining`): `Training Report` has `button_state == "lvmax"`, `Technical Report` & `Funds` have `button_state == "action"`, `read_multiplier == "x1"`.
   - `frame_0425` (`Mining` after empty): `read_ore == 0`, cards report `not_enough` / `lvmax`.
2. Simulated multi-frame interactive session tests (synthetic images / patched `inspect_cards` + `read_ore` + `read_multiplier`):
   - **Priority + `LvMAX` spillover**: Item 1 (`Training Report`) is `"lvmax"` -> skips to Item 2 (`Technical Report`) -> clicks until `Ore` drops to `0` -> clicks `Done` `(1755, 931)`.
   - **`Today's Limit: 0/10` spillover**: Skips `Daily` rules without futile clicks and spends on `Mining` / `Artifacts`.
   - **`Multiple` / `Maximal` cycling & guard**: Cycles `(1805, 175)` until `"x10"` or `"Max"` matches; aborts cycling cleanly if `max_cycles` exceeded without hanging.
   - **`step_down_to_x1` fallback**: When `"x10"` shows `"not_enough"` while `Ore > 0` and `step_down_to_x1=True`, drops to `"x1"` and buys remaining affordable levels before moving on.

Run: `pytest tests/test_tuneup.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 2: Implement `maze/tuneup.py`**

Implement left-tab selection (`Daily`, `Type Gear`, `Mining`, `Artifacts`) via active blue highlight vs coordinates (`(105, 315)`, `(105, 435)`, `(105, 595)`, `(105, 670)`), sub-tab selection (`x=400, 620, 840, 1055, y=175`), `Multiplier` cycle loop using `OcrEngine.read_text(TUNEUP_MULT_TEXT_BOX)`, 2x3/2x2 card slot inspection (using `classify_button_color` + OCR title/button text), `"Not enough Tatsumiya Ore"` toast dismissal/wait, `max_clicks_per_item` guard, detailed AALC-style `logger.status(...)` updates, and final `Done` click.

- [ ] **Step 3: Run tests and commit**

Run: `pytest tests/test_tuneup.py -v`
Expected: All passed.

```bash
git add src/muvluv_assist/maze/tuneup.py tests/test_tuneup.py
git commit -m "feat: add Tune-up priority spender with Multiplier toggle and LvMAX spillover"
```

---

### Task 7: Maze Dive FSM Runner, Hotkeys, CLI (`--dry-run`, `--calibrate-tuneup`) & Full Replay Test

**Files:**
- Create: `src/muvluv_assist/maze/runner.py`
- Create: `src/muvluv_assist/cli.py`
- Test: `tests/test_runner.py`

**Interfaces:**
- Consumes: `AppConfig`, `AssistLogger`, `GameWindowController`, `InputController`, `OcrEngine`, `classify_screen`, `maze.policies.*`, `TuneUpSpender`
- Produces:
  - `MazeRunner(cfg: AppConfig, window_ctrl: GameWindowController, input_ctrl: InputController, ocr: OcrEngine, logger: AssistLogger)`
    - `step_once() -> str` (returns action description or `"PAUSED"`/`"STOP"`/`"WAIT"`)
    - `run_loop(max_steps: int | None = None) -> int` (returns completed Maze runs count)
  - `cli.main(argv: list[str] | None = None) -> int` supporting `--config`, `--dry-run`, `--max-runs`, `--calibrate-tuneup`, `--verbose`

- [ ] **Step 1: Write failing end-to-end replay test in `tests/test_runner.py` (including promo & stall recovery)**

Mock `GameWindowController.capture_rgb` with a scripted frame sequence of real PNGs (`frame_0001` -> `frame_0003` -> `frame_0007` (`LOBBY` with `target_area=23` verifies `>` clicks) -> `frame_0009` -> `frame_0093` (`SKIP`) -> `frame_0032` (`VICTORY`) -> `frame_0034` (`SELECT_RELIC`) -> `frame_0194` (`SELECT_ROUTE` -> `REST`) -> `frame_0240`/`0243` (`EVENT`) -> `frame_0292` (`SHOP` -> `Leave`) -> `frame_0116` (`SEARCH_RESULTS`) -> `frame_0217` -> `frame_0425` (`TUNE_UP` `LvMAX` spillover -> `Done`) -> `frame_0430` (`Flash Relay Sale` `X`) -> `frame_0435` (Run 2 `LOBBY`, stops cleanly at `max_runs=1`)). Assert exact sequence of client click targets, `status.log` contains clear status entries (`Start Area`, `SKIP`, `Route`, `Relic`, `Search Results`, `Tune-up`, `Promo`), and repeated `UNKNOWN` beyond `stall_timeout_sec` saves a PNG into `logs/stalls/` and stops cleanly.

Run: `pytest tests/test_runner.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 2: Implement `maze/runner.py` and `cli.py`**

Implement `MazeRunner` with state-tracking context (`run_num`, `current_area`, `current_progress`, `last_state`, `unknown_since`, `paused`), Start Area `<` / `>` adjustment loop with max-step guard, post-click settle awareness (ignores `TRANSITION` frames cleanly), `TuneUpSpender` handoff on `ScreenState.TUNE_UP`, global `GetAsyncKeyState` polling for `F8` (pause/resume toggle) and `F9` (clean stop) without requiring extra hotkey daemon dependencies, plus `--dry-run` (swaps `DryRunInputController`) and `--calibrate-tuneup` (captures `Tune-up`, reads `Ore` & `Daily` limit & `Multiplier` text and prints calibrated ROI diagnostics).

- [ ] **Step 3: Run full test suite (`pytest`) and CLI `--help` check, then commit**

Run: `pytest -v; python -m muvluv_assist.cli --help`
Expected: All tests across all 6 test modules pass with 0 failures/warnings, and CLI prints help cleanly.

```bash
git add src/muvluv_assist/maze/runner.py src/muvluv_assist/cli.py tests/test_runner.py
git commit -m "feat: add Maze Dive FSM runner, hotkeys, CLI, and offline replay suite"
```

---

## Self-Review Check

- **Spec coverage:** Window wake + send-back (`Task 2`), `1920x1013` scaling (`Task 3`), fade debounce + `RapidOCR` + all Maze Dive states including `PROMO_POPUP` & `DEFEAT` (`Task 3`, `Task 4`), dynamic `▼SELECT▼` routing + Relic/Event/Shop/Support policies (`Task 5`), mandatory `Tune-up` `Multiple`/`Max` toggle + `LvMAX`/`Today's Limit`/`Not enough` spillover (`Task 6`), AALC-style logging + `F8`/`F9` + `--dry-run` + `--calibrate-tuneup` + replay tests (`Task 1`, `Task 7`).
- **Interface consistency:** Every downstream `Consumes` name matches upstream `Produces` verbatim (`AppConfig`, `AssistLogger`, `GameWindowController`, `InputController`, `Box`, `scale_point`, `scale_box`, `crop_canonical`, `classify_button_color`, `is_transition_frame`, `OcrEngine`, `ScreenState`, `ScreenObservation`, `classify_screen`, `RouteNode`, `TuneUpSpender`, `MazeRunner`).
- **Review Focus coverage:** All 5 failure modes have named tests directly inside Tasks 2, 3, 4, 5, 6, and 7.
