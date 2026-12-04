"""Persistent area-aware Tune-up progress tracker (`tuneup_state.json`)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

_LV_RATIO_RE = re.compile(r"Lv\s*(\d+)\s*/\s*(\d+)", re.IGNORECASE)


def parse_level_ratio(level_text: str) -> tuple[int | None, int | None]:
    """Parse `(current_lv, max_lv)` from OCR text like `'Lv20/50'`."""
    m = _LV_RATIO_RE.search(level_text or "")
    if m is None:
        return None, None
    return int(m.group(1)), int(m.group(2))


def _item_key(tab: str, sub_tab: str | None, item: str) -> str:
    return f"{tab}|{sub_tab or ''}|{item}"


@dataclass
class ItemProgress:
    """Saved level, max status, and last known x1 Ore cost for a single Tune-up item."""

    current_lv: int | None = None
    max_lv: int | None = None
    is_maxed: bool = False
    last_cost: int | None = None


@dataclass
class TuneUpTracker:
    """Persists Tune-up item levels/maxed state across restarts with area-cap invalidation."""

    path: Path
    last_area: int = 0
    daily_date: str = ""
    daily_exhausted: dict[str, bool] = field(default_factory=dict)
    items: dict[str, ItemProgress] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> TuneUpTracker:
        tracker = cls(path=Path(path))
        if tracker.path.is_file():
            try:
                raw = json.loads(tracker.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    tracker.last_area = int(raw.get("last_area", 0) or 0)
                    tracker.daily_date = str(raw.get("daily_date", "") or "")
                    de = raw.get("daily_exhausted", {})
                    if isinstance(de, dict):
                        tracker.daily_exhausted = {str(k): bool(v) for k, v in de.items()}
                    raw_items = raw.get("items", {})
                    if isinstance(raw_items, dict):
                        for k, v in raw_items.items():
                            if isinstance(v, dict):
                                tracker.items[str(k)] = ItemProgress(
                                    current_lv=v.get("current_lv"),
                                    max_lv=v.get("max_lv"),
                                    is_maxed=bool(v.get("is_maxed", False)),
                                    last_cost=v.get("last_cost"),
                                )
            except (OSError, ValueError, TypeError):
                pass
        tracker.rollover_daily_if_needed()
        return tracker

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "last_area": self.last_area,
            "daily_date": self.daily_date,
            "daily_exhausted": self.daily_exhausted,
            "items": {k: asdict(v) for k, v in self.items.items()},
        }
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def rollover_daily_if_needed(self, today_iso: str | None = None) -> bool:
        today = today_iso or date.today().isoformat()
        if self.daily_date != today:
            self.daily_date = today
            self.daily_exhausted.clear()
            return True
        return False

    def on_area_seen(self, area: int) -> bool:
        """Invalidate `is_maxed` flags when Maze Dive progresses to a higher Area."""
        if area <= self.last_area:
            return False
        self.last_area = area
        for prog in self.items.values():
            prog.is_maxed = False
        self.save()
        return True

    def reset(self) -> None:
        self.last_area = 0
        self.daily_date = date.today().isoformat()
        self.daily_exhausted.clear()
        self.items.clear()
        self.save()

    def mark_daily_exhausted(self, sub_tab: str | None) -> None:
        self.rollover_daily_if_needed()
        self.daily_exhausted[sub_tab or ""] = True
        self.save()

    def record_item(
        self,
        tab: str,
        sub_tab: str | None,
        item: str,
        *,
        current_lv: int | None = None,
        max_lv: int | None = None,
        is_maxed: bool = False,
        last_cost: int | None = None,
    ) -> None:
        key = _item_key(tab, sub_tab, item)
        prev = self.items.get(key) or ItemProgress()
        self.items[key] = ItemProgress(
            current_lv=current_lv if current_lv is not None else prev.current_lv,
            max_lv=max_lv if max_lv is not None else prev.max_lv,
            is_maxed=is_maxed,
            last_cost=last_cost if last_cost is not None else prev.last_cost,
        )
        self.save()

    def get_known_cost(self, tab: str, sub_tab: str | None, item: str) -> int | None:
        """Return the last recorded single-upgrade Ore cost for an item, if known."""
        prog = self.items.get(_item_key(tab, sub_tab, item))
        if prog is None or prog.last_cost is None or prog.last_cost <= 0:
            return None
        return int(prog.last_cost)

    def is_item_done(
        self,
        tab: str,
        sub_tab: str | None,
        item: str,
        *,
        target_mode: str = "max",
        target_level: int = 0,
    ) -> bool:
        if target_mode == "skip":
            return True
        if tab == "Daily":
            self.rollover_daily_if_needed()
            return bool(self.daily_exhausted.get(sub_tab or "", False))
        prog = self.items.get(_item_key(tab, sub_tab, item))
        if prog is None:
            return False
        if prog.is_maxed:
            return True
        if (
            target_mode == "level"
            and target_level > 0
            and prog.current_lv is not None
            and prog.current_lv >= target_level
        ):
            return True
        return False
