# Muv-LuvAssist (v1.2)

Background-capable OCR/vision game assistant for **Muv-Luv Girls Garden X** (`muv_luv_girlsgardenx_cl.exe`), featuring a frosted cyan-glass PySide6 desktop UI, Maze Dive automation, Tune-up priority spending, and a local Streamable HTTP MCP bridge.

## Features (v1.0 – v1.2)

- **Start-to-Maze-Dive Pathing (v1.2)**:
  - Automatically dismisses `"Sign in failed"` / connection modals, clicks `TOUCH TO START` on the Title Screen, navigates from **Home** (`Quest` tab) → **Quest Hub** (`MAZE DIVE`), and enters the Maze Dive Lobby.
- **Full Maze Dive Automation (v1.0)**:
  - **Start Area Selection**: Supports `current` (farm active area) or `fixed` (auto-adjusts `<` / `>` to target area).
  - **Combat & Outcomes**: Auto-clicks `SKIP`, handles `VICTORY` (including character-occluded banners & `Battle Report` fallback), and configurable `on_defeat` (`retry` or `stop`).
  - **Dynamic Routing & Encounters**: Multi-column `▼SELECT▼` node detection with low-HP `REST` override, two-phase `REST` (`Rest` choice → `Next`), `EVENT` priority/escape threshold, `SELECT RELIC` priority matching, `SHOP` priority & discount purchasing with `min_ore_keep`, optional `SUPPORT`, and `PROMO_POPUP` dismissal.
  - **Post-Run Tune-up Priority Spender**: Supports `Daily`, `Type Gear` (including white `Use` XP buttons), `Mining`, and `Artifacts`, multiplier cycling (`x1` / `x10` / `Max` with optional step-down to `x1`), `Today's Limit: 0/10` detection, and `LvMAX` / `Not enough materials` spillover.
- **Safety & Observability**:
  - Background `PrintWindow(flag=3)` capture + fast `fg_flash` `SendInput` (`15ms` / `18ms` / `15ms`, skipped when already foreground).
  - Global hotkeys (`F8` pause/resume, `F9` clean stop), 60s `UNKNOWN` stall timeout, 25-repeat stuck-action guard, `logs/status.log`, rotating `logs/debug.log`, and `logs/stalls/*.png`.
- **Frosted Cyan-Glass Desktop UI (v1.1+)**:
  - Frameless translucent PySide6 GUI with live `Log` panel, mascot overlay (`mascot.png`), `Dry Run` toggle, priority editors, dynamic Tune-up queue builder, and `config.yaml` persistence.
- **Desktop MCP Bridge**:
  - Streamable HTTP MCP server (`muvluv-assist-mcp`) exposing live capture, `fg_flash` click, OCR box inspection, and single-step Maze Dive execution on `http://127.0.0.1:8765/mcp`.

---

## Installation

**Requirements**: Windows 10/11 (64-bit), Python `3.14+`, game client `muv_luv_girlsgardenx_cl.exe` (`1920x1013` or scaled 16:9).

```powershell
git clone https://github.com/leydddddd/MuvLuvAssist.git
cd MuvLuvAssist
pip install -r requirements.txt
pip install --no-deps -e .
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

### 3. Desktop MCP Server (for live agent inspection)
```powershell
python -m muvluv_assist.mcp_server
```
Configured in `.agents/mcp_config.json` as `"serverUrl": "http://127.0.0.1:8765/mcp"`.

### 4. Zero-Flash Background via Hyper-V / Remote Desktop (Windows 10/11 Pro)
Because `UnityWndClass` ignores unfocused `PostMessage` mouse clicks on a single desktop, `fg_flash` briefly focuses the game for each click. For zero-flash execution on your main desktop, run the game and `muvluv-assist-ui` inside a **Hyper-V VM** (or second PC) and connect via `mstsc.exe` using `scripts/setup_local_rdp.ps1` (or the **Main → Background Session (Local RDP)** panel in the UI).

---

## Running Tests
```powershell
python -m pytest -v -W error
```
