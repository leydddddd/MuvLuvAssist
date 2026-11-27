"""Configuration schema, YAML deep-merge loader, and validation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

VALID_SPEND_MODES = ("single", "multiple", "maximal")
VALID_START_AREA_MODES = ("current", "fixed")
VALID_DEFEAT_MODES = ("retry", "stop")


def _default_tune_up_queue() -> list[TuneUpRule]:
    return [
        TuneUpRule(
            tab="Daily",
            sub_tab="Skill Report I",
            item="Aggressive Skill Report I",
        ),
        TuneUpRule(tab="Mining", item="Mining Rate (Training Report)"),
        TuneUpRule(tab="Mining", item="Mining Rate (Technical Report)"),
        TuneUpRule(tab="Mining", item="Mining Rate (Funds)"),
        TuneUpRule(tab="Artifacts", sub_tab="Physical", item="Artifact - ATK"),
        TuneUpRule(tab="Type Gear", sub_tab="Physical", item="Phys. Type Sensor"),
    ]


@dataclass
class WindowConfig:
    """Target game window and capture/input timing settings."""

    process_name: str = "muv_luv_girlsgardenx_cl.exe"
    window_title: str = "MUV-LUV GIRLS GARDEN X"
    canonical_size: tuple[int, int] = (1920, 1013)
    screenshot_interval_sec: float = 0.7
    click_cooldown_sec: float = 0.6
    mouse_down_ms: int = 35
    dry_run: bool = False


@dataclass
class StartAreaConfig:
    """Start Area selection mode before entering Maze Dive."""

    mode: str = "current"
    target_area: int = 23


@dataclass
class CombatConfig:
    """Combat auto-skip and defeat handling policy."""

    auto_skip: bool = True
    skip_retry_sec: float = 1.5
    on_defeat: str = "retry"


@dataclass
class RouteConfig:
    """Node priority and emergency rest HP threshold for SELECT ROUTE."""

    priority: list[str] = field(
        default_factory=lambda: [
            "SHOP",
            "REST",
            "EVENT",
            "BATTLE",
            "RISKY_BATTLE",
            "SUPPORT",
            "BOSS_BATTLE",
        ]
    )
    rest_hp_threshold: int = 60


@dataclass
class ShopConfig:
    """Transmission shop purchasing rules and ore reserve."""

    enabled: bool = True
    min_ore_keep: int = 100
    priority_relics: list[str] = field(
        default_factory=lambda: ["Vital Core", "Life Core"]
    )
    buy_discounted: bool = True


@dataclass
class EventConfig:
    """Event node decision preferences."""

    priority: list[str] = field(default_factory=lambda: ["Take Ore", "Escape"])
    escape_hp_threshold: int = 35


@dataclass
class SupportConfig:
    """Optional squad support recruitment preferences."""

    enabled: bool = False
    type_priority: list[str] = field(
        default_factory=lambda: ["Assault", "Support", "Guard"]
    )


@dataclass
class TuneUpRule:
    """Single priority item entry for post-run Tune-up spending."""

    tab: str
    item: str
    sub_tab: str | None = None
    spend_mode: str | None = None


@dataclass
class TuneUpConfig:
    """Mandatory post-Maze Tune-up spender configuration."""

    enabled: bool = True
    spend_mode: str = "maximal"
    multiple_label: str = "x10"
    maximal_label: str = "Max"
    step_down_to_x1: bool = True
    max_clicks_per_item: int = 25
    priority_queue: list[TuneUpRule] = field(default_factory=_default_tune_up_queue)


@dataclass
class RunnerConfig:
    """Main FSM loop hotkeys, stall detection, and run limit."""

    pause_hotkey: str = "F8"
    stop_hotkey: str = "F9"
    stall_timeout_sec: float = 60.0
    max_runs: int = 0


@dataclass
class AppConfig:
    """Top-level Maze Dive Assistant configuration."""

    window: WindowConfig = field(default_factory=WindowConfig)
    start_area: StartAreaConfig = field(default_factory=StartAreaConfig)
    combat: CombatConfig = field(default_factory=CombatConfig)
    route: RouteConfig = field(default_factory=RouteConfig)
    relic_priority: list[str] = field(
        default_factory=lambda: ["Double Strike", "Explosion", "Boost Gear", "Reflect"]
    )
    shop: ShopConfig = field(default_factory=ShopConfig)
    event: EventConfig = field(default_factory=EventConfig)
    support: SupportConfig = field(default_factory=SupportConfig)
    tune_up: TuneUpConfig = field(default_factory=TuneUpConfig)
    runner: RunnerConfig = field(default_factory=RunnerConfig)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge override mapping onto base mapping without mutating inputs."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _build_config(merged: dict[str, Any]) -> AppConfig:
    """Construct typed AppConfig dataclasses from a merged configuration dictionary."""
    window_raw = dict(merged["window"])
    canonical_size = window_raw["canonical_size"]
    if not isinstance(canonical_size, (list, tuple)) or len(canonical_size) != 2:
        raise ValueError("window.canonical_size must be a 2-element [width, height] sequence")
    window_raw["canonical_size"] = (int(canonical_size[0]), int(canonical_size[1]))

    tune_up_raw = dict(merged["tune_up"])
    queue_raw = tune_up_raw.get("priority_queue") or []
    tune_up_raw["priority_queue"] = [
        entry if isinstance(entry, TuneUpRule) else TuneUpRule(**entry)
        for entry in queue_raw
    ]

    return AppConfig(
        window=WindowConfig(**window_raw),
        start_area=StartAreaConfig(**merged["start_area"]),
        combat=CombatConfig(**merged["combat"]),
        route=RouteConfig(**merged["route"]),
        relic_priority=list(merged["relic_priority"] or []),
        shop=ShopConfig(**merged["shop"]),
        event=EventConfig(**merged["event"]),
        support=SupportConfig(**merged["support"]),
        tune_up=TuneUpConfig(**tune_up_raw),
        runner=RunnerConfig(**merged["runner"]),
    )


def validate_config(cfg: AppConfig) -> None:
    """Validate configuration invariants and raise ValueError on invalid values."""
    w, h = cfg.window.canonical_size
    if w <= 0 or h <= 0:
        raise ValueError("window.canonical_size dimensions must be positive")
    if cfg.window.screenshot_interval_sec <= 0:
        raise ValueError("window.screenshot_interval_sec must be positive")
    if cfg.window.click_cooldown_sec < 0.5:
        raise ValueError("window.click_cooldown_sec must be >= 0.5")
    if cfg.window.mouse_down_ms <= 0:
        raise ValueError("window.mouse_down_ms must be positive")

    if cfg.start_area.mode not in VALID_START_AREA_MODES:
        raise ValueError(
            f"Invalid start_area.mode {cfg.start_area.mode!r}; expected one of {VALID_START_AREA_MODES}"
        )
    if cfg.start_area.target_area < 1:
        raise ValueError("start_area.target_area must be >= 1")

    if cfg.combat.on_defeat not in VALID_DEFEAT_MODES:
        raise ValueError(
            f"Invalid combat.on_defeat {cfg.combat.on_defeat!r}; expected one of {VALID_DEFEAT_MODES}"
        )

    if cfg.tune_up.spend_mode not in VALID_SPEND_MODES:
        raise ValueError(
            f"Invalid tune_up.spend_mode {cfg.tune_up.spend_mode!r}; expected one of {VALID_SPEND_MODES}"
        )
    for rule in cfg.tune_up.priority_queue:
        if rule.spend_mode is not None and rule.spend_mode not in VALID_SPEND_MODES:
            raise ValueError(
                f"Invalid rule.spend_mode {rule.spend_mode!r} for {rule.item!r}; "
                f"expected one of {VALID_SPEND_MODES}"
            )
    if cfg.tune_up.max_clicks_per_item < 1:
        raise ValueError("tune_up.max_clicks_per_item must be >= 1")

    if cfg.runner.stall_timeout_sec <= 0:
        raise ValueError("runner.stall_timeout_sec must be positive")
    if cfg.runner.max_runs < 0:
        raise ValueError("runner.max_runs must be >= 0")


def load_config(path: Path) -> AppConfig:
    """Load YAML configuration from `path`, deep-merge over defaults, and validate."""
    raw_text = Path(path).read_text(encoding="utf-8")
    loaded = yaml.safe_load(raw_text) or {}
    if not isinstance(loaded, dict):
        raise ValueError(f"Configuration root in {path} must be a mapping")

    override = dict(loaded)
    if "relic" in override:
        relic_section = override.pop("relic")
        if isinstance(relic_section, dict) and "priority" in relic_section:
            override.setdefault("relic_priority", relic_section["priority"])

    defaults = asdict(AppConfig())
    merged = _deep_merge(defaults, override)
    cfg = _build_config(merged)
    validate_config(cfg)
    return cfg
