<div align="center">

### Muv-LuvAssist

---

<div>
    <img alt="Version" src="https://img.shields.io/badge/version-2.7.0-00b4d8?style=flat-square">
    <img alt="Python" src="https://img.shields.io/badge/Python-3.14%2B-3776AB?style=flat-square&logo=python&logoColor=white">
    <img alt="Platform" src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?style=flat-square">
    <img alt="BepInEx" src="https://img.shields.io/badge/Direct%20Bridge-BepInEx%206%20IL2CPP-6f42c1?style=flat-square">
</div>

<br>

A Python + BepInEx IL2CPP PC game assistant powered by OpenCV, RapidOCR, offline `MasterDataPackage` decoding, an offline 6-slot team-formation solver, and a frosted cyan-glass PySide6 desktop UI for **Muv-Luv Girls Garden X**. Automates **Daily Routines**, **Maze Dive**, **Battle Simulation**, **School Tactical Exercises**, **Extracurricular & Idle Mining**, and post-run **Tune-up** spending with minimal disruption to your desktop.

</div>

---

## Features

### 1. Automation Runners
- **Start-to-Mode Pathing**:
  - Automatically dismisses `"Sign in failed"` / connection modals, clicks `TOUCH TO START` on the Title Screen, closes `PROMO_POPUP` overlays, and navigates from **Home** → **Quest Hub** → target mode.
- **Daily Routine Orchestrator (`DailyRoutineRunner`)**:
  - Runs enabled daily phases sequentially — **Extracurricular Activities** → **Idle Mining** → **Battle Simulation** → **Exercises** → **Maze Dive** — halting cleanly on user/hotkey stop.
- **Maze Dive Automation (`MazeRunner`)**:
  - **Start Area Modes**: `current` (farm active area), `fixed` (auto-adjust `<` / `>` to `target_area`), or `progression` (advance through areas).
  - **Combat & Outcomes**: Auto-clicks `SKIP`, handles `VICTORY` (including character-occluded banners & `Battle Report` fallback), and supports configurable `on_defeat` (`retry` or `stop`).
  - **Dynamic Routing & Encounters**: Multi-column `▼SELECT▼` node detection with low-HP `REST` override, `EVENT` priority and `escape_hp_threshold`, `SELECT RELIC` priority matching, `SHOP` priority & discounted purchasing with `min_ore_keep`, optional `SUPPORT` squad recruitment, and `SEARCH_RESULTS` handling.
- **Post-Run Tune-up Priority Spender (`TuneUpSpender` & `TuneUpTracker`)**:
  - Supports `Daily`, `Type Gear` (including white `Use` XP buttons), `Mining`, and `Artifacts`.
  - Multiplier cycling (`x1` / `x10` / `Max` with optional step-down to `x1`), `Today's Limit` detection, `LvMAX` / `Not enough materials` spillover, optional `sweep_type_gear_fallback`, and persistent progress tracking (`tuneup_state.json`).
- **Battle Simulation Automation (`SimulationRunner`)**:
  - Supports `all_attributes`, `aggressive`, `smart`, `shy`, `cute`, and `daily_then_all` (`aggressive` → `smart` → `shy` → `cute` → `all_attributes`).
  - Configurable `auto_run`, `max_defeat_retries`, `stop_on_zero_attempts`, `auto_formation` (`none`, `attack`, `defense`, `balance`), and `equip_memory`.
- **School Tactical Exercises (`ExercisesRunner`)**:
  - Automates Exercise runs with configurable `difficulty` (`highest`, etc.), `auto_skip`, `stop_on_zero_attempts`, `max_defeat_retries`, `auto_formation`, and `equip_memory`.
- **Extracurricular & Idle Mining (`ExtracurricularRunner`)**:
  - Collects completed Volunteer tasks (`collect_all`), dispatches available tasks (`do_all`), and collects Idle Mining rewards (`idle_mining_collect`), with safe opt-in guards for gem spending (`allow_gem_refresh: false`, `allow_gem_time_saving: false`).

### 2. Offline Master Data & Unit-Matching Solver
- **Offline BestHTTP `MasterDataPackage` Loader (`muvluv_assist.data.master_db`)**:
  - Reads the game's local BestHTTP cache (`content.cache`, MessagePack + `Lz4BlockArray`, read-only) to index all **210 master tables** (`CharacterMaster`, `SkillMaster`, `EnemyMaster`, `EnemyPartyMaster`, `QuestMaster`, `SimulationMaster`, `MazeRelicMaster`, `PartyBonus*`, etc.) without needing network interception.
- **Stage Threat Analyzer & 6-Slot Team Solver (`muvluv_assist.solver`)**:
  - Resolves Simulation / Quest / EnemyParty stages into a 6-slot threat report (`StageThreatReport`) including enemy attributes, roles, and AoE/line targeting patterns (`AllPawns`, `FrontLine`, `BackLine`, column attacks).
  - Computes unit stats at any `(level, rarity)` from your owned roster (`roster.yaml` or live Direct Bridge sync) and scores 6-slot (`Front 0..2`, `Back 3..5`) formations using the 5-way attribute wheel (`Aggressive > Smart > Shy > Cute > Comical > Aggressive`) and `PartyBonus*` synergy rules.

### 3. Direct Bridge Plugin (`bridge_plugin/` — BepInEx 6 IL2CPP)
An optional in-process BepInEx 6 IL2CPP plugin (`MuvLuvBridge`) exposing a localhost-only HTTP bridge on `http://127.0.0.1:8766`:
- **True Background UI Clicking**: Dispatches clicks directly through Unity's `EventSystem` / UI hierarchy (`POST /click`, `GET /ui`) without stealing OS focus or moving your cursor (falls back automatically to `fg_flash` Win32 `SendInput` if the bridge is not running).
- **Live `MemoryDB` Sync (`GET /roster`, `GET /state`)**: Reads your owned characters, levels, rarities, and game state directly from `Assets.Api.MemoryDB` with 100% accuracy (no OCR needed for roster sync).
- **Global Speed Modifier (`1.0x` – `10.0x`)**: Adjusts Unity `Time.timeScale` via `POST /battle/config` (`2x–4x` is generally smooth for UI transitions and battle replays; `5x–10x` is experimental and may cause animation/transition stutter).
- **Battle Skip & Debug Overlay Controls**: Optional `bypass_skip_lock`, direct `POST /battle/skip`, and toggling the compiled-in `NoaDebugger` overlay (`Toggle NoaDebugger Overlay`).

### 4. MCP Desktop Bridge (`muvluv-assist-mcp`)
- Runs a local Streamable HTTP MCP server (`127.0.0.1:8765`) for inspecting frames, OCR regions, and state transitions from external AI/tooling clients.

### Highlights
- **Background Capture & Dual Input Modes**: `PrintWindow(flag=3)` background frame capture, plus seamless switching between `Direct Bridge` (`127.0.0.1:8766`) and fast `fg_flash` Win32 `SendInput`.
- **Safety & Observability**: `60s` `UNKNOWN` stall timeout, stuck-action guard, `logs/status.log`, rotating `logs/debug.log`, and automatic `logs/stalls/*.png` captures on stalls.

---

## Installation & Running from Source

### Requirements
- **OS**: Windows 10 / 11 (64-bit)
- **Python**: `3.14+`
- **Game Client**: `muv_luv_girlsgardenx_cl.exe` (`1920x1013` or scaled 16:9)
- *(Optional, for Direct Bridge)*: **.NET 6+ SDK** and **BepInEx 6 (Unity.IL2CPP)** installed in your game folder

### Python Setup

```powershell
# Clone the repository
git clone https://github.com/leydddddd/MuvLuvAssist.git
cd MuvLuvAssist

# Install dependencies and editable package
pip install -r requirements.txt
pip install --no-deps -e .
```

This registers three console entrypoints: `muvluv-assist`, `muvluv-assist-ui`, and `muvluv-assist-mcp`.

### Installing or Building the Direct Bridge Plugin (Optional)

#### One-Click Setup (Recommended)
1. Open the Desktop UI (`muvluv-assist-ui`) → **Settings → Direct Bridge Options**.
2. Click **Install / Update Bridge Plugin...** and select your `MuvLuvGGX` folder.
3. If **BepInEx 6 (Unity.IL2CPP x64)** is not yet installed, `MuvLuvAssist` will offer to automatically download and install it alongside `MuvLuvBridge.dll`.
4. Restart the game, verify `http://127.0.0.1:8766/health`, and select **Direct Bridge** mode. *(Use **Uninstall Bridge...** anytime to cleanly remove `MuvLuvBridge.dll` or BepInEx 6.)*

#### Building from Source / Packaging a Release
1. Install **BepInEx 6 (Unity.IL2CPP x64)** into your `MuvLuvGGX` directory and launch the game once so `BepInEx\interop\*.dll` assemblies are generated.
2. Build `bridge_plugin/MuvLuvBridge.csproj`, passing your game directory via `-p:GameDir`:

```powershell
dotnet build bridge_plugin\MuvLuvBridge.csproj -p:GameDir="C:\Games\MuvLuvGGX"
```

3. Or package a full Windows release zip (`MuvLuvAssist.exe` + `MuvLuvBridge.dll` + `config.yaml` + `README.md`):

```powershell
.\scripts\package_release.ps1 -GameDir "C:\Games\MuvLuvGGX"
```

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

---

## Configuration (`config.yaml`)

[`config.yaml`](config.yaml) is deep-merged onto the defaults in [`src/muvluv_assist/config.py`](src/muvluv_assist/config.py) and can be edited directly or saved from the Desktop UI:

| Section | Purpose |
| :--- | :--- |
| `window` | Target process/title, `1920x1013` canonical size, `input_mode` (`fg_flash` / `bridge`), `bridge_url`, `bypass_skip_lock`, `battle_time_scale` (`1.0`–`10.0`), `min_battle_interval_sec`, click timings, `dry_run`. |
| `start_area` | Start area `mode` (`current`, `fixed`, `progression`) and `target_area`. |
| `combat` | `auto_skip`, `skip_retry_sec`, and `on_defeat` (`retry` / `stop`). |
| `route` | Node `priority` order and `rest_hp_threshold`. |
| `relic_priority` | Ordered list of preferred relic names during `SELECT_RELIC`. |
| `shop` | `enabled`, `min_ore_keep`, `priority_relics`, and `buy_discounted`. |
| `event` | Event choice `priority` and `escape_hp_threshold`. |
| `support` | Optional squad support recruitment (`enabled`, `type_priority`). |
| `tune_up` | `spend_mode` (`single`, `multiple`, `maximal`), multiplier labels, `sweep_type_gear_fallback`, and `priority_queue`. |
| `runner` | Global `pause_hotkey`, `stop_hotkey`, `stall_timeout_sec`, and `max_runs`. |
| `simulation` | `tower`, `auto_run`, `max_defeat_retries`, `auto_formation`, `equip_memory`, and `stop_on_zero_attempts`. |
| `extracurricular` | `enabled`, `collect_all`, `do_all`, `allow_gem_refresh`, `idle_mining_collect`, and `allow_gem_time_saving`. |
| `exercises` | `difficulty`, `auto_skip`, `stop_on_zero_attempts`, `max_defeat_retries`, `auto_formation`, and `equip_memory`. |
| `daily` | Toggles for `DailyRoutineRunner`: `run_extracurricular`, `run_idle_mining`, `run_simulation`, `run_exercises`, `run_maze_dive`. |

---

## Running Tests

```powershell
python -m pytest -v
```

---

## Acknowledgements

Built on top of great open-source libraries:

| Project | Role |
| :--- | :--- |
| [PySide6](https://doc.qt.io/qtforpython-6/) | Frosted cyan-glass desktop GUI |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) & [ONNX Runtime](https://onnxruntime.ai/) | Fast offline OCR text & digit recognition |
| [OpenCV](https://opencv.org/) & [Pillow](https://python-pillow.org/) | Frame processing, cropping, and color/button matching |
| [BepInEx](https://github.com/BepInEx/BepInEx) | Unity IL2CPP plugin framework for the optional Direct Bridge |
| [msgpack](https://github.com/msgpack/msgpack-python) & [lz4](https://github.com/python-lz4/python-lz4) | Offline `MasterDataPackage` cache decoding |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Streamable HTTP desktop bridge (`muvluv-desktop`) |
| [PyYAML](https://pyyaml.org/) & [Rich](https://github.com/Textualize/rich) | Configuration loading and terminal output |

---

## Disclaimer

This project is open-source and intended for personal/educational use only. It runs locally on your machine (with optional localhost-only bridges on `127.0.0.1:8765` and `127.0.0.1:8766`). You are responsible for complying with the game's Terms of Service and assume all risks associated with using automation tools or plugins.

---

## Final Notes

If you find this project helpful, consider giving it a ⭐ Star on GitHub, opening an issue for bugs or suggestions, or submitting a pull request!
