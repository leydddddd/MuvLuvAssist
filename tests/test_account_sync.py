"""Unit tests for Milestone 1 — Full Live Account Sync."""

from __future__ import annotations

from pathlib import Path

from muvluv_assist.solver.account_sync import (
    format_account_summary,
    load_account_snapshot,
    parse_account_snapshot,
    save_account_snapshot,
)
from muvluv_assist.win32.input import DirectBridgeInputController


def test_parse_save_load_and_format_account_snapshot(tmp_path: Path):
    payload = {
        "ok": True,
        "memory_db_ready": True,
        "characters": [{"character_id": 100201, "level": 95, "rarity": 7}],
        "character_skills": [
            {"id": 1, "character_id": 100201, "skill_master_id": 10, "level": 5},
            {"id": 2, "character_id": 100201, "skill_master_id": 11, "level": 4},
        ],
        "memories": [{"id": 1, "memory_master_id": 500}],
        "modules": [{"id": 1, "character_id": 100201, "module_master_id": 3, "tier": 2, "level": 10}],
        "actuators": [{"id": 1, "actuator_master_id": 1, "level": 12}],
        "minings": [{"id": 1, "mining_master_id": 1, "current_level": 15, "point": 200, "today_skip_count": 1}],
        "volunteers": [
            {"id": 1, "volunteer_master_id": 1, "completed_count": 2, "started_at": "2026-12-04T01:00:00+00:00"},
            {"id": 2, "volunteer_master_id": 2, "completed_count": 0, "started_at": None},
        ],
        "missions": [
            {"id": 1, "mission_master_id": 10, "current_count": 1, "is_cleared": True, "is_reward_received": False, "category": 1},
            {"id": 2, "mission_master_id": 11, "current_count": 1, "is_cleared": True, "is_reward_received": True, "category": 1},
        ],
        "items": [{"id": 1, "item_master_id": 100, "stock": 500}],
        "currencies": [{"id": 1, "money": 123456, "free_gem": 900}],
    }

    snap = parse_account_snapshot(payload)
    assert len(snap.characters) == 1
    assert len(snap.character_skills) == 2
    assert snap.mining_level == 15
    assert snap.active_volunteers == 1
    assert snap.claimable_missions == 1
    assert snap.money == 123456
    assert snap.free_gem == 900

    out_path = tmp_path / "account_snapshot.json"
    save_account_snapshot(snap, out_path)
    loaded = load_account_snapshot(out_path)
    assert loaded is not None
    assert loaded.to_dict() == snap.to_dict()

    summary = format_account_summary(loaded)
    assert "1 units" in summary
    assert "2 skills" in summary
    assert "Mining Lv.15" in summary
    assert "1/2 volunteers active" in summary
    assert "1 claimable missions" in summary


def test_direct_bridge_get_account_snapshot(monkeypatch):
    ctrl = DirectBridgeInputController(cooldown_sec=0.0, bridge_url="http://127.0.0.1:8766")
    called: list[str] = []

    def fake_get(path: str):
        called.append(path)
        return {"ok": True, "characters": []}

    monkeypatch.setattr(ctrl, "_get_json", fake_get)
    res = ctrl.get_account_snapshot()
    assert called == ["/account"]
    assert res == {"ok": True, "characters": []}
