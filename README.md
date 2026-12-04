<div align="center">

### Muv-LuvAssist

---

<div>
    <img alt="Version" src="https://img.shields.io/badge/version-2.10.0-00b4d8?style=flat-square">
    <img alt="Python" src="https://img.shields.io/badge/Python-3.14%2B-3776AB?style=flat-square&logo=python&logoColor=white">
    <img alt="Platform" src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?style=flat-square">
</div>

<br>

A lightweight Windows desktop companion and automation assistant for **Muv-Luv Girls Garden X**. Built with a clean frosted-glass interface, it takes care of repetitive daily chores, Maze Dives, Battle Simulations, Exercises, and post-run Tune-up spending while staying out of your way.

</div>

---

## What It Can Do

### Automated Game Modes
- **One-Click Daily Routine**: Runs your enabled daily tasks in order — Extracurricular tasks, Idle Mining collection, Battle Simulation, Exercises, and Maze Dive — and stops cleanly whenever you press the stop hotkey.
- **Maze Dive**: Handles starting areas (farm current area, lock to a target area, or push progression), auto-skips battles, chooses optimal map paths with low-HP rest safety, picks preferred relics, shops for discounts while keeping an ore reserve, recruits support units, and retries or stops on defeat.
- **Post-Run Tune-up Spender**: Automatically spends earned Ore across Daily, Type Gear, Mining, and Artifacts tabs according to your priority list, handles daily limits and maxed-out upgrades, and remembers progress between runs.
- **Battle Simulation & Exercises**: Clears daily attribute towers and Tactical Exercises with configurable auto-formation, memory equipping, attempt tracking, and defeat retries.
- **Extracurricular & Idle Mining**: Collects finished Volunteer tasks, dispatches new ones, and claims Idle Mining rewards — with built-in safeguards so it never spends your Gems unless you explicitly allow it.
- **Automatic Start-to-Play**: Dismisses title screens, connection prompts, and promo popups automatically to reach your chosen mode.

### Offline Team Builder & Stage Guide
- **Smart Team Recommendations**: Reads the game's local data cache offline to inspect enemy squads, attributes, and targeting patterns, then recommends balanced 6-unit formations tailored to your owned roster and team-synergy bonuses.
- **Instant Roster Sync**: Sync your owned units, levels, and rarities directly from the running game in one click (no manual typing required).

### Optional Direct Bridge (True Background Mode)
For players who want the smoothest experience, Muv-LuvAssist includes an optional one-click game plugin:
- **Hands-Free Background Play**: Clicks menus and buttons directly inside the game without stealing window focus or moving your mouse cursor.
- **Custom Game Speed (`1.0x` – `10.0x`)**: Speed up menus and battle replays (`2x–4x` is recommended for smooth playback; `5x–10x` is available as an experimental option).
- **Skip & Quality-of-Life Controls**: Streamlines battle skipping and includes an optional toggle for the game's built-in overlay tools.
- **Safe & Easy Setup**: Install, update, or completely remove the plugin directly from the app's Settings page with one click.

### Built-In Safety
- Runs completely locally on your PC, pauses anytime with **`F8`**, stops cleanly with **`F9`**, and automatically detects stalls or stuck screens with helpful logs.

---

## Quick Start

### Option 1: Portable Release (Recommended)
1. Download the latest `MuvLuvAssist-vX.X.X-win64.zip` from the **Releases** page and extract it anywhere.
2. Run **`MuvLuvAssist.exe`**.
3. *(Optional, for true background play)* Open **Settings → Direct Bridge Options**, click **Install / Update Bridge Plugin...**, and select your game folder. If the required plugin loader (BepInEx 6) isn't installed yet, the app can set it up for you automatically.
4. Launch **Muv-Luv Girls Garden X** and start your preferred mode!

### Option 2: Run from Source

**Requirements:** Windows 10 / 11 (64-bit) and Python `3.14+`

```powershell
git clone https://github.com/leydddddd/MuvLuvAssist.git
cd MuvLuvAssist

pip install -r requirements.txt
pip install --no-deps -e .

# Launch the Desktop App
muvluv-assist-ui
```

*(CLI mode is also available via `muvluv-assist --dry-run` or `muvluv-assist --max-runs 0`. To package a portable release zip yourself, run `.\scripts\package_release.ps1 -GameDir "C:\Path\To\MuvLuvGGX"`.)*

### Default Hotkeys
- **`F8`** — Pause / Resume
- **`F9`** — Stop cleanly

*(All settings and hotkeys can be customized in the Desktop UI or in [`config.yaml`](config.yaml).)*

---

## Milestones & Roadmap

- [x] **Milestone 1 — Full Live Account Sync**: Expand one-click game sync beyond unit levels to automatically read skills, memories, modules, actuators, mining timers, volunteers, and active missions.
- [x] **Milestone 2 — Smart Maze Relic & Tune-Up Advisor**: Score relic choices and tune-up upgrades automatically using offline game data to boost Maze Dive clear rates.
- [ ] **Milestone 3 — Team Builder for Every Mode**: Expand the 6-unit team solver from Battle Simulation to cover Main Quests, Maze Bosses, Exercises, and Circle Battles.
- [ ] **Milestone 4 — Resource & Upgrade Planner**: Add an offline calculator to compute exact upgrade material costs and highlight the best stages to farm for your roster.
- [ ] **Milestone 5 — Expanded One-Click Daily Routine**: Add automatic Login Bonus collection, Mission claiming, and Daily Spot interactions into the Daily Routine runner.
- [ ] **Milestone 6 — Post-Battle Performance Breakdown**: Display per-unit damage, healing, buff/debuff, and turn summaries after battles to help fine-tune your formations.

---

## Acknowledgements

Built with the help of great open-source projects:

- [PySide6](https://doc.qt.io/qtforpython-6/) — Desktop interface
- [RapidOCR](https://github.com/RapidAI/RapidOCR) & [OpenCV](https://opencv.org/) — Screen and text recognition
- [BepInEx](https://github.com/BepInEx/BepInEx) — Plugin framework for optional Direct Bridge mode
- [PyYAML](https://pyyaml.org/), [Rich](https://github.com/Textualize/rich), [msgpack](https://github.com/msgpack/msgpack-python), and [lz4](https://github.com/python-lz4/python-lz4)

---

## Disclaimer

This project is open-source and intended for personal and educational use only. Everything runs locally on your machine. You are responsible for complying with the game's Terms of Service and assume all risks associated with using automation tools or plugins.

---

If you find this project helpful, feel free to leave a ⭐ Star on GitHub, report bugs in Issues, or open a pull request!
