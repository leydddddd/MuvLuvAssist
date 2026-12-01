from pathlib import Path
import tomllib

from PIL import Image
import pytest

from muvluv_assist.config import AppConfig, SupportConfig, TuneUpRule, load_config
from muvluv_assist.logging_setup import AssistLogger


def test_load_default_config():
    cfg = load_config(Path("config.yaml"))
    assert isinstance(cfg, AppConfig)
    assert cfg.window.process_name == "muv_luv_girlsgardenx_cl.exe"
    assert cfg.window.window_title == "MUV-LUV GIRLS GARDEN X"
    assert cfg.window.canonical_size == (1920, 1013)
    assert cfg.window.screenshot_interval_sec == pytest.approx(0.7)
    assert cfg.window.click_cooldown_sec == pytest.approx(0.6)
    assert cfg.window.mouse_down_ms == 18
    assert cfg.window.pre_click_settle_ms == 15
    assert cfg.window.post_click_settle_ms == 15
    assert cfg.window.dry_run is False
    assert cfg.start_area.mode in ("current", "fixed", "progression")
    assert cfg.combat.auto_skip is True
    assert cfg.runner.pause_hotkey == "F8"
    assert cfg.runner.stop_hotkey == "F9"
    assert cfg.runner.stall_timeout_sec == pytest.approx(60.0)
    assert len(cfg.relic_priority) >= 1
    assert cfg.support.type_priority == ["Physical", "EN", "Agile"]
    assert SupportConfig().type_priority == ["Physical", "EN", "Agile"]
    assert cfg.tune_up.spend_mode in ("single", "multiple", "maximal")
    assert len(cfg.tune_up.priority_queue) >= 1
    assert isinstance(cfg.tune_up.priority_queue[0], TuneUpRule)


def test_load_config_deep_merges_partial_yaml_and_validates(tmp_path):
    partial = tmp_path / "partial.yaml"
    partial.write_text(
        "window:\n  dry_run: true\nstart_area:\n  mode: fixed\n  target_area: 23\n",
        encoding="utf-8",
    )
    cfg = load_config(partial)
    assert cfg.window.dry_run is True
    assert cfg.window.process_name == "muv_luv_girlsgardenx_cl.exe"
    assert cfg.start_area.mode == "fixed"
    assert cfg.start_area.target_area == 23
    assert len(cfg.tune_up.priority_queue) >= 1


def test_load_config_rejects_invalid_spend_mode(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("tune_up:\n  spend_mode: bogus\n", encoding="utf-8")
    with pytest.raises(ValueError, match="spend_mode"):
        load_config(bad)


def test_load_config_rejects_invalid_start_area_mode_and_cooldown(tmp_path):
    bad_mode = tmp_path / "bad_mode.yaml"
    bad_mode.write_text("start_area:\n  mode: random\n", encoding="utf-8")
    with pytest.raises(ValueError, match="start_area.mode"):
        load_config(bad_mode)

    bad_cooldown = tmp_path / "bad_cooldown.yaml"
    bad_cooldown.write_text("window:\n  click_cooldown_sec: 0.2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="click_cooldown_sec"):
        load_config(bad_cooldown)


def test_status_logger_separates_info_and_debug_and_saves_stall(tmp_path):
    logger = AssistLogger(log_dir=tmp_path)
    logger.update_panel(
        run_num=1,
        area="023",
        progress="2/5",
        ore="190",
        state="SELECT_ROUTE",
        paused=False,
    )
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
    assert stall.name.endswith("_unknown.png")


def test_logger_handles_rich_markup_like_strings(tmp_path):
    logger = AssistLogger(log_dir=tmp_path, verbose=True)
    try:
        logger.status("OCR text=[/] and [/bold cyan]")
        logger.debug("OCR raw roi=(0,0,10,10) text=[/dim] [/]")
        logger.update_panel(
            run_num=2,
            area="023[/]",
            progress="1/5",
            ore="190[/dim]",
            state="UNKNOWN",
            paused=True,
        )
    finally:
        logger.close()

    status_txt = (tmp_path / "status.log").read_text(encoding="utf-8")
    debug_txt = (tmp_path / "debug.log").read_text(encoding="utf-8")
    assert "OCR text=[/] and [/bold cyan]" in status_txt
    assert "text=[/dim] [/]" in debug_txt


def test_pyproject_packaging_and_gitignore_entries():
    root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    req_deps = [
        line.strip()
        for line in (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert pyproject["project"]["dependencies"] == req_deps
    assert pyproject["project"]["scripts"]["muvluv-assist"] == "muvluv_assist.cli:main"
    assert pyproject["tool"]["setuptools"]["packages"]["find"]["where"] == ["src"]

    gitignore_lines = {
        line.strip()
        for line in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    assert {"*.egg-info/", "build/", "dist/"} <= gitignore_lines


def test_load_config_preserves_defaults_on_none_sections(tmp_path):
    cfg_path = tmp_path / "none_sections.yaml"
    cfg_path.write_text(
        "window:\nshop:\nrelic:\ntune_up:\nsupport:\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    defaults = AppConfig()
    assert cfg.window == defaults.window
    assert cfg.shop == defaults.shop
    assert cfg.relic_priority == defaults.relic_priority
    assert cfg.tune_up == defaults.tune_up
    assert cfg.support == defaults.support


@pytest.mark.parametrize(
    ("yaml_text", "expected_key"),
    [
        ("bogus_top: 1\n", "bogus_top"),
        ("shop:\n  bogus_shop: true\n", "bogus_shop"),
        ("relic:\n  bogus_relic: []\n", "bogus_relic"),
        (
            "tune_up:\n  priority_queue:\n    - tab: Daily\n      item: Skill\n      bogus_rule: 42\n",
            "bogus_rule",
        ),
    ],
)
def test_load_config_rejects_unknown_keys_with_value_error(
    tmp_path, yaml_text: str, expected_key: str
):
    bad = tmp_path / "unknown.yaml"
    bad.write_text(yaml_text, encoding="utf-8")
    with pytest.raises(ValueError, match=expected_key):
        load_config(bad)


@pytest.mark.parametrize(
    "yaml_text",
    [
        "[]\n",
        "- item1\n- item2\n",
        "\"just a string\"\n",
        "shop: 123\n",
        "relic: \"bad\"\n",
        "tune_up:\n  priority_queue: \"not_a_list\"\n",
        "tune_up:\n  priority_queue:\n    - \"not_a_dict\"\n",
    ],
)
def test_load_config_rejects_non_mapping_root_and_sections(tmp_path, yaml_text: str):
    bad = tmp_path / "non_mapping.yaml"
    bad.write_text(yaml_text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(bad)


