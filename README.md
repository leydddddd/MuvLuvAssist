<div align="center">

<img src="./mascot.png" alt="Muv-LuvAssist Mascot" width="220" />

### Muv-LuvAssist

**Background-capable OCR & Vision Assistant for Muv-Luv Girls Garden X**

---

<div>
    <img alt="Version" src="https://img.shields.io/badge/version-2.0.0-00b4d8?style=flat-square">
    <img alt="Python" src="https://img.shields.io/badge/Python-3.14%2B-3776AB?style=flat-square&logo=python&logoColor=white">
    <img alt="Platform" src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?style=flat-square">
</div>

<br>

A Python-based PC game assistant powered by OpenCV, RapidOCR, and a frosted cyan-glass PySide6 desktop UI for **Muv-Luv Girls Garden X** (`muv_luv_girlsgardenx_cl.exe`).

Designed to automate repetitive **Maze Dive** runs, **Battle Simulations**, and post-run **Tune-up** spending with minimal disruption to your desktop.

</div>

---

## Features

- **Start-to-Mode Pathing**:
  - Automatically dismisses `"Sign in failed"` / connection modals, clicks `TOUCH TO START` on the Title Screen, closes `PROMO_POPUP` overlays, and navigates from **Home** (`Quest` tab) → **Quest Hub** (`MAZE DIVE` or `SIMULATE BATTLE`).
- **Maze Dive Automation (`MazeRunner`)**:
  - **Start Area Modes**: `current` (farm active area), `fixed` (auto-adjust `<` / `>` to `target_area`), or `progression` (advance through areas).
  - **Combat & Outcomes**: Auto-clicks `SKIP`, handles `VICTORY` (including character-occluded banners & `Battle Report` fallback), and supports configurable `on_defeat` (`retry` or `stop`).
  - **Dynamic Routing & Encounters**: Multi-column `▼SELECT▼` node detection with low-HP `REST` override, `EVENT` priority and `escape_hp_threshold`, `SELECT RELIC` priority matching, `SHOP` priority & discounted purchasing with `min_ore_keep`, optional `SUPPORT` squad recruitment, and `SEARCH_RESULTS` handling.
- **Post-Run Tune-up Priority Spender (`TuneUpSpender`)**:
  - Supports `Daily`, `Type Gear` (including white `Use` XP buttons), `Mining`, and `Artifacts`.
  - Multiplier cycling (`x1` / `x10` / `Max` with optional step-down to `x1`), `Today's Limit` detection, `LvMAX` / `Not enough materials` spillover, and optional `sweep_type_gear_fallback` to spend leftover Ore.
- **Battle Simulation Automation (`SimulationRunner`)**:
  - Supports `all_attributes`, `aggressive`, `smart`, `shy`, `cute`, and `daily_then_all` (`aggressive` → `smart` → `shy` → `cute` → `all_attributes`).
  - Configurable `auto_run`, `max_defeat_retries`, `stop_on_zero_attempts`, and `auto_formation` (`none`, `attack`, `defense`, `balance`).
- **Frosted Cyan-Glass Desktop UI (`muvluv-assist-ui`)**:
  - Frameless translucent PySide6 GUI with a live `Log` panel, mascot overlay, `Dry Run` toggle, `Maze Dive` and `Simulation` configuration pages, dynamic Tune-up queue builder, and `config.yaml` persistence.
- **Desktop MCP Bridge (`muvluv-assist-mcp`)**:
  - Local Streamable HTTP MCP server (`http://127.0.0.1:8765/mcp`) exposing live capture, `fg_flash` click, OCR box inspection, and single-step Maze Dive execution.

### Highlights

- **Background Capture & Fast Input**: Uses `PrintWindow(flag=3)` for background frame capture and fast `fg_flash` `SendInput` (`15ms` pre-click / `18ms` mouse-down / `15ms` post-click settle, skipped when already foreground).
- **16:9 Canonical Scaling**: Targets `1920x1013` canonical client coordinates and scales cleanly across 16:9 window sizes.
- **Safety & Observability**: `60s` `UNKNOWN` stall timeout, stuck-action guard, `logs/status.log`, rotating `logs/debug.log`, and automatic `logs/stalls/*.png` captures on stalls.

---

## Installation & Running from Source

### Requirements

- **OS**: Windows 10 / 11 (64-bit)
- **Python**: `3.14+`
- **Game Client**: `muv_luv_girlsgardenx_cl.exe` (`1920x1013` or scaled 16:9)

### Setup

```powershell
# Clone the repository
git clone https://github.com/leydddddd/MuvLuvAssist.git
cd MuvLuvAssist

# Install dependencies and editable package
pip install -r requirements.txt
pip install --no-deps -e .
```

This registers three console entrypoints: `muvluv-assist`, `muvluv-assist-ui`, and `muvluv-assist-mcp`.

---

## Usage

### 1. Desktop UI (Recommended)

```powershell
muvluv-assist-ui
```

*(or `muvluv-assist --ui`)*

### 2. CLI Mode

```powershell
# Safe diagnostic pass (logs planned clicks without sending Win32 input)
muvluv-assist --dry-run

# Inspect Tune-up Ore, Multiplier, Today's Limit, and visible cards
muvluv-assist --calibrate-tuneup

# Live run (F8 = Pause/Resume, F9 = Stop)
muvluv-assist --max-runs 0
```

| Flag | Description |
| :--- | :--- |
| `--config <path>` | Path to YAML configuration file (defaults to `./config.yaml` if present). |
| `--dry-run` | Run a single bounded diagnostic pass without sending Win32 input. |
| `--max-runs <n>` | Maximum Maze Dive runs before stopping (`0` = unlimited). |
| `--calibrate-tuneup` | Wake the game window, inspect Tune-up ROIs/cards, and exit. |
| `--verbose` | Print `DEBUG` diagnostics to the console in addition to `logs/debug.log`. |
| `--log-dir <dir>` | Directory for `status.log`, `debug.log`, and `stalls/` PNGs (default: `logs`). |
| `--ui` | Launch the PySide6 desktop UI. |

### Hotkeys

- **`F8`**: Pause / Resume the active runner
- **`F9`**: Stop cleanly

*(Hotkeys are configurable under `runner` in [`config.yaml`](config.yaml).)*

### Configuration (`config.yaml`)

[`config.yaml`](config.yaml) is deep-merged onto the defaults in [`src/muvluv_assist/config.py`](src/muvluv_assist/config.py) and can be edited directly or saved from the Desktop UI:

| Section | Purpose |
| :--- | :--- |
| `window` | Target process/title, `1920x1013` canonical size, capture interval, click timings, `dry_run`. |
| `start_area` | Start area `mode` (`current`, `fixed`, `progression`) and `target_area`. |
| `combat` | `auto_skip`, `skip_retry_sec`, and `on_defeat` (`retry` / `stop`). |
| `route` | Node `priority` order and `rest_hp_threshold`. |
| `relic_priority` | Ordered list of preferred relic names during `SELECT_RELIC`. |
| `shop` | `enabled`, `min_ore_keep`, `priority_relics`, and `buy_discounted`. |
| `event` | Event choice `priority` and `escape_hp_threshold`. |
| `support` | Optional squad support recruitment (`enabled`, `type_priority`). |
| `tune_up` | `spend_mode` (`single`, `multiple`, `maximal`), multiplier labels, `sweep_type_gear_fallback`, and `priority_queue`. |
| `runner` | Global `pause_hotkey`, `stop_hotkey`, `stall_timeout_sec`, and `max_runs`. |
| `simulation` | `tower`, `auto_run`, `max_defeat_retries`, `auto_formation`, and `stop_on_zero_attempts`. |

### Background Execution (Zero-Flash via Hyper-V / Local RDP)

Because `UnityWndClass` ignores unfocused `PostMessage` mouse clicks on a single desktop, `fg_flash` briefly focuses the game for each click. For zero-flash execution on your main desktop, run the game and `muvluv-assist-ui` inside a **Hyper-V VM** (or second PC) and connect via `mstsc.exe` using [`scripts/setup_local_rdp.ps1`](scripts/setup_local_rdp.ps1) (or the **Main → Background Session (Local RDP)** panel in the UI).

### Desktop MCP Server

```powershell
muvluv-assist-mcp
```

*(or `python -m muvluv_assist.mcp_server`)*

Configured in [`.agents/mcp_config.json`](.agents/mcp_config.json) as `muvluv-desktop` on `http://127.0.0.1:8765/mcp`:

| Tool | Description |
| :--- | :--- |
| `wake_and_capture` | Wake the game window if minimized, send it back, capture PNG, and classify screen state. |
| `capture_and_inspect` | Capture the current background frame without waking and classify it. |
| `click_canonical` | Click canonical `1920x1013` coordinates `(x, y)` via `fg_flash` and optionally capture after. |
| `ocr_box` | Run RapidOCR on a canonical `(x1, y1, x2, y2)` region of the current frame. |
| `step_maze_once` | Execute one `MazeRunner.step_once()` cycle and return the action and resulting state. |

---

## Project Structure

```text
MuvLuvAssist/
├── .agents/mcp_config.json         # Local MCP client configuration
├── config.yaml                     # Runtime YAML configuration
├── mascot.png                      # UI mascot overlay asset
├── pyproject.toml                  # Package metadata, entrypoints, pytest config
├── requirements.txt                # Runtime & test dependencies
├── scripts/
│   └── setup_local_rdp.ps1         # Windows 10/11 Pro Local RDP setup helper
├── src/muvluv_assist/
│   ├── cli.py                      # `muvluv-assist` CLI entrypoint
│   ├── config.py                   # Dataclass schema & YAML deep-merge loader
│   ├── logging_setup.py            # Status & rotating debug loggers
│   ├── mcp_server.py               # `muvluv-assist-mcp` Streamable HTTP server
│   ├── maze/
│   │   ├── policies.py             # Route, relic, shop, event, and support policies
│   │   ├── runner.py               # Maze Dive FSM runner & hotkey/stall handling
│   │   ├── states.py               # ScreenState enum & OpenCV/RapidOCR classifier
│   │   └── tuneup.py               # Post-run Tune-up priority spender
│   ├── simulation/
│   │   └── runner.py               # Battle Simulation FSM runner
│   ├── ui/
│   │   └── app.py                  # `muvluv-assist-ui` PySide6 desktop GUI
│   ├── vision/
│   │   ├── matcher.py              # Color/template/button matchers
│   │   ├── ocr.py                  # RapidOCR wrapper & numeric/ratio parsers
│   │   └── roi.py                  # Canonical 1920x1013 ROI boxes & coordinates
│   └── win32/
│       ├── input.py                # `FgFlashInputController` & `DryRunInputController`
│       └── window.py               # `GameWindowController` & `PrintWindow` capture
└── tests/                          # Unit & FSM test suite
```

---

## Running Tests

```powershell
python -m pytest -v -W error
```

---

## Roadmap

- [ ] **Main Tab Automation**: Auto-claim (Daily, Weekly, Achievement, Extracurricular, Mining) and Extracurricular tasks
- [ ] **Main Quest** automation
- [ ] **Exercises** automation
- [ ] **Event** automation

---

## Acknowledgements

Built on top of great open-source libraries:

| Project | Role |
| :--- | :--- |
| [PySide6](https://doc.qt.io/qtforpython-6/) | Frosted cyan-glass desktop GUI |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) & [ONNX Runtime](https://onnxruntime.ai/) | Fast offline OCR text & digit recognition |
| [OpenCV](https://opencv.org/) & [Pillow](https://python-pillow.org/) | Frame processing, cropping, and color/button matching |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Streamable HTTP desktop bridge (`muvluv-desktop`) |
| [PyYAML](https://pyyaml.org/) & [Rich](https://github.com/Textualize/rich) | Configuration loading and terminal output |

---

## Disclaimer

This project is open-source and intended for personal/educational use only. It runs locally on your machine (with an optional local-only MCP bridge on `127.0.0.1:8765`). You are responsible for complying with the game's Terms of Service and assume all risks associated with using automation tools.

---

## Final Notes

If you find this project helpful, consider giving it a ⭐ Star on GitHub, opening an issue for bugs or suggestions, or submitting a pull request!
