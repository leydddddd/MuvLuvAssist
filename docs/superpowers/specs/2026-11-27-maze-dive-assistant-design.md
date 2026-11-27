# Muv-Luv Girls Garden X — Maze Dive Background Assistant Design

**Date:** 2026-11-27
**Status:** Draft for Review
**Selected Architecture:** Approach 1 (Hybrid OpenCV + Cropped RapidOCR Finite State Machine, `rich` CLI + YAML config)

---

## 1. Goal & Scope

Build a background-capable PC game assistant for **Muv-Luv Girls Garden X** (`muv_luv_girlsgardenx_cl.exe`) modeled after **AALC**, focused on automating repeatable **Maze Dive** farming runs:

1. Wake the game window once at startup if minimized/unrendered and return it behind active user windows.
2. Enter/verify the configured **Start Area** and run Maze Dive end-to-end (`Prepare` -> `Explore` -> `5` or `10` nodes).
3. Handle all Maze Dive node screens using configurable priority rules (`SELECT ROUTE`, `COMBAT` + auto-`SKIP`, `VICTORY`, `SELECT RELIC`, `EVENT`, `REST`, `SHOP` / `TRANSMISSION`, optional `Support`, `SEARCH RESULTS`, and promo popups).
4. **Mandatory post-run resource spending (`Tune-up`)**: Spend earned **Tatsumiya Ore** according to an ordered **Priority Spending** list, supporting **`Multiple` vs `Maximal`** UI multiplier modes and automatic spillover when an item hits **`LvMAX`**, **`Stock: 0`**, or **`Today's Limit: 0/10`**.
5. Provide **AALC-style live status logging** showing run progress, node choices, relics, spending decisions, and rotating debug logs.

### Deferred to Later Iterations (Out of Scope for v1)
- PySide6 GUI wrapper (core automation engine stays UI-agnostic so a GUI can wrap it later).
- Non-Maze daily tasks, gacha, shop claims, or squad/team-formation swaps.
- Automatic `Unch. Area` push mode after defeat.

---

## 2. Project Layout (`d:\Games and Apps\Coding\MuvLuvAssist`)

```text
MuvLuvAssist/
├── config.yaml                  # User-editable priorities, limits, spend order, hotkeys
├── requirements.txt             # pillow, numpy, opencv-python, rapidocr-onnxruntime, pyyaml, rich, pytest
├── src/
│   └── muvluv_assist/
│       ├── __init__.py
│       ├── cli.py               # Entrypoint (--run, --dry-run, --calibrate-tuneup, status UI)
│       ├── config.py            # Dataclass loader & schema validation for config.yaml
│       ├── logging_setup.py     # Dual loggers (live rich status + status.log + rotating debug.log)
│       ├── win32/
│       │   ├── window.py        # Process/HWND discovery, startup wake + z-order send-back, PrintWindow capture
│       │   └── input.py         # Pluggable input backend (default: verified fg_flash SendInput)
│       ├── vision/
│       │   ├── roi.py           # Normalized 1920x1013 ROI coordinates & runtime scaling helper
│       │   ├── matcher.py       # OpenCV color masks / template checks + fade/transition stability guard
│       │   └── ocr.py           # Cropped RapidOCR wrapper with CLAHE/contrast preprocessing
│       └── maze/
│           ├── states.py        # Screen state enums & screen classifier
│           ├── policies.py      # Route scoring, Relic ranking, Event/Shop/Support decision helpers
│           ├── tuneup.py        # Tune-up tab navigator, Multiplier switcher, Priority Spender
│           └── runner.py        # Main Maze Dive finite state machine & watchdog/recovery loop
├── assets/
│   └── templates/               # Optional cropped UI templates (buttons, icons, X, SKIP)
├── tests/
│   ├── fixtures/                # Symlink/references or selected frames from explore_captures/run_20261127_083507
│   ├── test_states.py           # State classification against captured PNGs
│   ├── test_policies.py         # Route/Relic/Shop/Event/Tune-up logic unit tests
│   └── test_tuneup.py           # LvMAX, Today's Limit, Not enough materials, Multiple/Max spillover tests
└── docs/
    └── superpowers/specs/
```

Existing spike artifacts (`spike_explore.py`, `spike_background_test.ps1`, `spike_captures/`, `explore_captures/`) remain untouched as test references during implementation and can be cleaned up afterward.

---

## 3. Window Lifecycle, Capture & Background Input

Verified directly against `muv_luv_girlsgardenx_cl.exe` (Unity IL2CPP + Unity New Input System):

### 3.1 Startup Window Handshake ("Wake Once, Send Back")
- Locate main visible top-level window matching `muv_luv_girlsgardenx_cl.exe` (`UnityWndClass`).
- Remember user's current foreground `prev_fg`.
- If `IsIconic(hwnd)` is true **or** initial `PrintWindow(flag=3)` frame fails mean-brightness check (black/unpainted swapchain):
  1. Restore without keeping focus long-term (`ShowWindow(hwnd, SW_SHOWNOACTIVATE)` -> if still black, brief `SetForegroundWindow` + `200ms` wait).
  2. Re-verify `PrintWindow(flag=3)` yields a non-black `1920x1013` client image.
  3. Restore `prev_fg` to foreground and push game behind user's windows (`SetWindowPos(..., HWND_BOTTOM, ...)` or restoring `prev_fg` on top), **never minimizing** the game window.

### 3.2 Capture & Coordinate Normalization
- Capture via `user32.PrintWindow(hwnd, hdc_mem, PW_CLIENTONLY | PW_RENDERFULLCONTENT)` (`flag=3`).
- Canonical design resolution: **`1920x1013`** client area. All ROIs and click points are defined in canonical `(x, y)` coordinates and scaled linearly by `(client_w / 1920, client_h / 1013)` if window dimensions differ slightly.

### 3.3 Input Delivery (`fg_flash`)
- Unfocused `WM_LBUTTONDOWN` and unfocused `SendInput` are ignored by Unity's New Input System (`probe-clicks` confirmed `mean_diff <= 0.12`), whereas **`fg_flash`** reliably registers clicks (`mean_diff = 81.77`):
  - Record `(prev_fg, cursor_pos)` -> `AttachThreadInput` + `SetForegroundWindow(hwnd)` -> `SetCursorPos(screen_xy)` -> `SendInput` left down (`~35ms`) + left up -> restore `cursor_pos` and `prev_fg`.
- Enforce minimum inter-click cooldown (`mouse_action_interval: 0.6s`) and configurable loop poll (`screenshot_interval: 0.7s`).
- Hotkeys: `F8` toggles pause/resume cleanly without losing state; `F9` / `Ctrl+C` exits gracefully.

---

## 4. Vision, Transition Debounce & Cropped OCR

Following AALC's hybrid pattern while minimizing CPU cost:

1. **Transition & Fade Guard (`matcher.py`)**:
   - Captures taken mid-fade (e.g., white battle-end flash or `SELECT RELIC` fade-out showing `Suspend` only) must **not** trigger premature clicks.
   - Require either consistent state classification across consecutive check or minimum post-click settle wait (`~0.5s–0.8s`), and skip frames whose global contrast/fade signature indicates an active transition.
2. **Fast Color / Button Checks (`OpenCV`)**:
   - Bottom-right pink CTA (`Prepare`, `Explore`, `Select Route`, `Next`, `OK`).
   - Bottom-right white button (`Leave`, `Done`).
   - Top-right cyan `SKIP` button (`~(1800, 95)`).
   - White `X` close icon (`~(1805, 65)`) on promo overlays (`Flash Relay Sale`), and cyan/orange/pink state on `Tune-up` action buttons.
3. **Cropped `RapidOCR` (ONNX PP-OCRv4 CPU)**:
   - Run OCR **only on small ROI crops** relevant to the candidate screen (e.g., top-center title `SELECT RELIC` / `SELECT ROUTE` / `SEARCH RESULTS` / `Tune-up`, `Progress X/Y`, `Start Area [0XX]`, `Tatsumiya Ore`, card headers inside the `▼SELECT▼` band, Relic card titles/body, Shop rows, `Multiplier` badge, `Today's Limit`).
   - Apply light contrast stretch / binarization where text sits over glowing blue cave backgrounds.

---

## 5. Maze Dive State Machine & Priority Policies

### 5.1 Screen States & Transitions

| State | Detection Signals | Action |
|---|---|---|
| `PROMO_POPUP` | `"Flash Relay Sale"` / `"Purchased"` modal overlay / `X` at `(1805, 65)` | Click `OK` (`(960, 900)`) on `Purchased`, else click `X` `(1805, 65)` to return to Lobby. |
| `OUTSIDE_MAZE` | Bottom nav (`Quest`) or Quest Hub (`MAZE DIVE` card) | Click `Quest` `(1158, 953)` or `MAZE DIVE` `(1577, 400)`. |
| `LOBBY` | Header `Maze Dive`, `Start Area [0XX]`, pink `Prepare` | If `start_area.mode == "fixed"`, OCR `0XX` and click `<` / `>` (`(989, 355)` / `(1834, 352)`) until `target_area` matches; then click `Prepare` `(1725, 827)`. |
| `QUEST_PREP` | Header `Quest Preparation`, pink `Explore` | Log run start, click `Explore` `(1728, 942)`. |
| `COMBAT` | `TURN xx/10`, `QUEST`, top-right `SKIP` | If `combat.auto_skip` and `SKIP` visible, click `SKIP` `(1800, 95)` every `~1.5s`; otherwise wait. |
| `VICTORY` | `VICTORY` header + solid bottom-right pink `Next` | Wait until `Next` button is solid (post-MVP animation), click `Next` `(1742, 937)`. |
| `DEFEAT` | Non-victory battle end / `Failed` / `Try Again` / `Retire` | Log defeat; per `on_defeat` config either return to lobby (`Next`/`Retire`) to restart or stop safely. |
| `SELECT_RELIC` | Header `SELECT RELIC` + 3 relic cards | OCR 3 card titles & body; score by `relic_priority` (ordered keywords/names, tie-break by category icon or slot); click best card. |
| `SELECT_ROUTE` | Header `SELECT ROUTE` + `▼SELECT▼` column beam | OCR node headers (`REST`, `EVENT`, `SHOP`, `BATTLE`, `RISKY_BATTLE`, `BOSS_BATTLE`) inside active column + bottom-strip lowest squad HP%; pick highest priority node (bump `REST` to top if `min_hp_pct < rest_hp_threshold`); click card if needed, verify right preview matches, click `Select Route` `(1700, 920)`. |
| `EVENT` | Split scene: dark right panel, 2 `SELECT` bars or outcome + `Next` | On choice screen: OCR choice bars and pick matching `event_priority` (default `Take Ore` / `Escape` configurable by HP threshold); on outcome screen: click `Next` `(1720, 935)`. |
| `REST` | Split scene `Breather` / healing text + `Next` | Click `Next` `(1720, 935)`. |
| `SHOP` | `TRANSMISSION` + 6 Relic cards + `Purchase` + `Leave` | If `shop.enabled`: read current Ore, OCR visible card titles/prices/`%OFF` vs `shop.priority_relics` & `min_ore_keep`, click affordable highest-priority `Purchase` (wait for `Purchased` toast fade); otherwise click `Leave` `(1760, 930)`. |
| `SUPPORT_TYPE` / `SUPPORT_LIST` / `SELECT_HELPER` | `Select type for Support` / `Join` cards / `Select Helper` (`OK`) | If `support.enabled`: pick `support.type_priority[0]`, click top/preferred `Join`, click `OK` `(1702, 947)`; if disabled: click `Leave` `(1760, 930)`. |
| `SEARCH_RESULTS` | Header `SEARCH RESULTS` + `Tatsumiya Ore Final Total` + `Next` | Log run summary (`Area`, `Progress`, `Final Ore`), click `Next` `(1746, 954)` -> enters `Tune-up`. |
| `TUNE_UP` | Header `Tune-up` + Ore counter + `Multiplier` + 4 left tabs + `Done` | Execute **Section 6 Mandatory Tune-up Spender**, then click `Done` `(1755, 931)`. |
| `UNKNOWN` | Any unrecognized frame for `> stall_timeout_sec` | Save diagnostic PNG to `logs/stalls/`, attempt safe recovery or pause & alert user. |

---

## 6. Post-Maze `Tune-up` Priority Spender Design

This stage is **mandatory after every completed Maze Dive run** before clicking `Done`.

### 6.1 UI Model (Observed in `Tune-up`)
- **Top-right Ore Balance**: Reads total available `Tatsumiya Ore` (`0`..`N`).
- **Top-right Multiplier Toggle**: Pill showing `Multiplier | <mode> | [cycle icon]`. Clicking cycles step size (e.g., `x1` / `multiple` such as `x5`/`x10` / `Max`). OCR reads the active multiplier text after each click so cycling stops cleanly on the user's configured target (`single`, `multiple`, or `maximal` / `Max`) without assuming exact wrap order.
- **4 Left Category Tabs**:
  1. `Daily` (sub-tabs: `Skill Report I`, `Skill Report II`, `Disk`, `Unit`) — shows `Stock: N`, **`Purchase | <cost>`** (or dark disabled when capped), and footer **`Today's Limit: X/10`**.
  2. `Type Gear` (sub-tabs: `Physical`, `EN`, `Agile`) — 4 gear cards per element (`Sensor`, `Actuator`, `Battery`, `Jet Engine`) with **`Power-up | <cost>`**, cyan **`Not enough materials`**, or orange **`LvMAX`**.
  3. `Mining` (no sub-tabs) — 3 items (`Mining Rate (Funds)`, `Mining Rate (Training Report)`, `Mining Rate (Technical Report)`).
  4. `Artifacts` (sub-tabs: `Physical`, `EN`, `Agile`) — 5 stats per element (`HP`, `ATK`, `DEF`, `AS`, `CRT`).

### 6.2 Priority Spending & Spillover Algorithm

```text
1. Read Ore balance. If Ore == 0 -> log "Ore=0, skipping Tune-up" -> click Done.
2. Iterate rules in config.tune_up.priority_queue:
   For each rule (tab, sub_tab, item_name):
     a. Navigate to tab (and sub_tab if applicable).
     b. Set Multiplier pill to rule.spend_mode (or global tune_up.spend_mode:
        "single" | "multiple" | "maximal").
        - If Daily tab, read footer "Today's Limit: X/Y"; if X == 0 -> skip Daily rules!
     c. Locate target card by OCR title match (fixed grid fallback + OCR verify).
     d. Inspect card button state (OCR + button color):
        - Orange "LvMAX" -> mark item maxed in session cache & advance to next rule!
        - "Stock: 0" or disabled dark Purchase button -> advance to next rule!
        - Cyan "Not enough materials":
            * If multiplier is currently "multiple" and config.tune_up.step_down_to_x1 is true:
              cycle back to "x1" and re-check affordability before giving up on this item!
            * Otherwise, log "Insufficient Ore for <item> (cost > Ore)" and advance to next rule
              (cheaper items later in Priority Queue can still be bought!).
        - Pink "Power-up" / "Purchase":
            * Read displayed cost (if affordable <= Ore): click button, wait ~0.45s, handle
              any "Not enough Tatsumiya Ore" toast cleanly, re-read Ore & card state, loop until
              card becomes LvMAX / Stock 0 / Today's Limit 0 / Not enough materials.
3. Exit loop once Ore == 0 OR all priority_queue rules are exhausted/maxed -> click Done.
```

### 6.3 Example `config.yaml` Tune-up Block
```yaml
tune_up:
  enabled: true
  spend_mode: "maximal"         # "single" (x1) | "multiple" (e.g. x5/x10) | "maximal" (Max)
  multiple_label: "x10"         # OCR match string when spend_mode == "multiple"
  maximal_label: "Max"          # OCR match string when spend_mode == "maximal" (case-insensitive)
  step_down_to_x1: true         # Drop to x1 if remaining Ore cannot afford a Multiple batch
  max_clicks_per_item: 25       # Safety guard against infinite UI loops
  priority_queue:
    - { tab: "Daily", sub_tab: "Skill Report I", item: "Aggressive Skill Report I" }
    - { tab: "Mining", item: "Mining Rate (Training Report)" }
    - { tab: "Mining", item: "Mining Rate (Technical Report)" }
    - { tab: "Mining", item: "Mining Rate (Funds)" }
    - { tab: "Artifacts", sub_tab: "Physical", item: "Artifact - ATK" }
    - { tab: "Type Gear", sub_tab: "Physical", item: "Phys. Type Sensor" }
```

---

## 7. AALC-Style Status Logging & Observability

1. **Live Terminal Status (`rich`)**:
   - Compact header pinned above rolling `[INFO]` lines:
     `Run #3 | Area 024 | Node 4/10 | Ore: 190 | State: SELECT_ROUTE | Mode: RUNNING (F8 Pause)`
2. **Human-Readable Status Log (`logs/status.log`)**:
   - Timestamped UTF-8 milestones matching AALC's operational clarity, e.g.:
     - `[INFO] [Run #1 | Area 023] Entered Maze Dive -> Start Area verified: 023`
     - `[INFO] [Run #1 | Area 023 | 2/5] Route options: [RISKY_BATTLE, BATTLE, BATTLE] -> Choosing Node 2 (BATTLE)`
     - `[INFO] [Run #1 | Area 023 | 2/5] Combat started -> Clicked SKIP -> VICTORY`
     - `[INFO] [Run #1 | Area 023 | 2/5] Relic options: [Explosion, Boost Gear, Reflect] -> Picked Explosion`
     - `[INFO] [Run #1 | Search Results] Area 023 Cleared | Ore Obtained: 296`
     - `[INFO] [Tune-up | Ore: 296] Mining Rate (Training Report) is LvMAX -> moving to Mining Rate (Technical Report)`
     - `[INFO] [Tune-up | Ore: 246 -> 0] Upgraded Mining Rate (Technical Report) Lv8 -> Lv12 -> Clicking Done`
3. **Rotating Debug Log (`logs/debug.log`) + Stall Dumps (`logs/stalls/`)**:
   - Logs ROI OCR text, template confidence scores, click coordinates, and transition timings (never flooded onto the main status panel).
   - Saves any unrecognized screen after `stall_timeout_sec` (`60s`) so missing templates or UI updates can be diagnosed offline immediately.

---

## 8. Verification & Calibration Plan

1. **Offline State & Policy Verification (`pytest`, before any live run)**:
   - Replay captured `1920x1013` PNGs from `explore_captures/run_20261127_083507/` across every state (`OUTSIDE_MAZE`, `LOBBY`, `QUEST_PREP`, `COMBAT`, `VICTORY`, `SELECT_RELIC`, `SELECT_ROUTE`, `EVENT`, `REST`, `SHOP`, `SUPPORT_*`, `SEARCH_RESULTS`, `TUNE_UP`, `PROMO_POPUP`, and fade frames `0167`/`0387`).
   - Mock-test `Tune-up` priority spillover (`LvMAX`, `Today's Limit: 0/10`, `Not enough materials`, `multiple -> x1` step-down).
2. **Safe Live Dry-Run (`--dry-run`)**:
   - Runs on user's desktop with `fg_flash` disabled: captures live frames via `PrintWindow`, wakes minimized window once, logs exact detected states, OCR values, and planned `(x, y)` click targets without clicking anything.
3. **Live One-Pass Tune-up Check (`--calibrate-tuneup`)**:
   - Confirms exact `Multiplier` cycle text labels (`x1` -> ... -> `Max`) and `Daily` / `Disk` / `Unit` sub-tab positions before enabling continuous automated spending.
