from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from muvluv_assist.maze.states import ScreenObservation, ScreenState, classify_screen
from muvluv_assist.vision.ocr import OcrEngine, OcrLine, parse_int, parse_ratio
from muvluv_assist.vision.roi import (
    ORE_PILL_BOX,
    PROGRESS_BOX,
    START_AREA_DIGITS_BOX,
    Box,
    crop_canonical,
    pil_to_bgr,
)


def _find_capture_dir() -> Path:
    found_explore = False
    for parent in Path(__file__).resolve().parents:
        explore_dir = parent / "explore_captures"
        if explore_dir.is_dir():
            found_explore = True
            candidate = explore_dir / "run_20261127_083507"
            if candidate.is_dir():
                return candidate
    if not found_explore:
        pytest.skip("local explore_captures/ folder is absent")
    raise AssertionError("explore_captures/ exists but run_20261127_083507 is missing")


def _load_frame(prefix: str) -> np.ndarray:
    cap_dir = _find_capture_dir()
    matches = sorted(cap_dir.glob(f"{prefix}_*.png"))
    assert matches, f"Missing capture frame with prefix {prefix}"
    bgr = cv2.imread(str(matches[0]), cv2.IMREAD_COLOR)
    assert bgr is not None
    return bgr


@pytest.fixture(scope="module")
def ocr_engine() -> OcrEngine:
    return OcrEngine()


def test_parse_helpers_and_ocr_validation(ocr_engine: OcrEngine):
    assert parse_int("020") == 20
    assert parse_int("Ore: 1,296") == 1296
    assert parse_int("no digits") is None
    assert parse_ratio("Progress 2/5") == "2/5"
    assert parse_ratio("4/10") == "4/10"
    assert parse_ratio("none") is None

    with pytest.raises(ValueError):
        ocr_engine.read_lines(np.zeros((0, 10, 3), dtype=np.uint8))

    blank = np.zeros((48, 120, 3), dtype=np.uint8)
    assert ocr_engine.read_lines(blank) == []
    assert ocr_engine.read_text(blank) == ""
    assert ocr_engine.read_int(blank) is None


def test_find_capture_dir_skips_when_explore_captures_absent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    fake_test_file = tmp_path / "tests" / "test_states.py"
    fake_test_file.parent.mkdir(parents=True)
    monkeypatch.setattr(sys.modules[__name__], "__file__", str(fake_test_file))

    with pytest.raises(pytest.skip.Exception, match="explore_captures"):
        _find_capture_dir()

    (tmp_path / "explore_captures").mkdir()
    with pytest.raises(AssertionError, match="run_20261127_083507"):
        _find_capture_dir()


def test_ocr_engine_reads_tiny_upscaled_crop(ocr_engine: OcrEngine):
    # Tiny 24px-tall synthetic label triggers the <40px 2x upscale path.
    img = Image.new("RGB", (180, 24), (245, 245, 245))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=18)
    draw.text((8, 2), "209", fill=(20, 20, 20), font=font)
    tiny_bgr = pil_to_bgr(img)
    lines = ocr_engine.read_lines(tiny_bgr, enhance=False)
    assert lines and isinstance(lines[0], OcrLine)
    assert isinstance(lines[0].box, Box)
    assert 0 <= lines[0].box.x1 < lines[0].box.x2 <= 180
    assert 0 <= lines[0].box.y1 < lines[0].box.y2 <= 24
    assert ocr_engine.read_int(tiny_bgr) == 209


def test_ocr_engine_reads_real_crops(ocr_engine: OcrEngine):
    f0007 = _load_frame("frame_0007")
    assert ocr_engine.read_int(crop_canonical(f0007, START_AREA_DIGITS_BOX)) == 20

    f0292 = _load_frame("frame_0292")
    assert ocr_engine.read_int(crop_canonical(f0292, ORE_PILL_BOX)) == 209

    f0063 = _load_frame("frame_0063")
    assert parse_ratio(ocr_engine.read_text(crop_canonical(f0063, PROGRESS_BOX))) == "2/5"


def test_dark_backed_defeat_and_victory_with_pink_cta_not_shadowed_by_event(
    ocr_engine: OcrEngine,
):
    font_lg = ImageFont.load_default(size=96)
    font_sm = ImageFont.load_default(size=44)

    for title, subtitle, cta, expected in (
        ("DEFEAT", "Operation Failed", "Retire", ScreenState.DEFEAT),
        ("VICTORY", "Area Cleared", "Next", ScreenState.VICTORY),
        ("CTORY", "Area Cleared", "Next", ScreenState.VICTORY),
    ):
        # Solid dark backdrop (#0c0c0c) in top-right (_SPLIT_DARK_BOX) + banner below y=115
        # + full-coverage pink button in BOTTOM_RIGHT_CTA_BOX (1530, 800, 1845, 985).
        img = Image.new("RGB", (1920, 1013), (12, 12, 12))
        draw = ImageDraw.Draw(img)
        draw.rectangle((420, 180, 1500, 470), fill=(68, 24, 38), outline=(235, 220, 225), width=4)
        draw.text((710, 210), title, fill=(255, 240, 240), font=font_lg)
        draw.text((710, 345), subtitle, fill=(235, 205, 210), font=font_sm)
        draw.rectangle((220, 540, 1450, 820), fill=(210, 220, 235), outline=(90, 140, 200), width=3)
        draw.rectangle((1540, 830, 1835, 970), fill=(250, 70, 145))
        draw.text((1635, 875), cta, fill=(255, 255, 255), font=font_sm)
        bgr = pil_to_bgr(img)

        obs = classify_screen(bgr, ocr_engine)
        assert obs.state == expected, f"Expected {expected} for {title}, got {obs}"


def test_synthetic_defeat_and_unknown_and_transition(ocr_engine: OcrEngine):
    # Realistic dark-themed screen with defeat banner text (must not look like a blank fade).
    img = Image.new("RGB", (1920, 1013), (24, 34, 62))
    draw = ImageDraw.Draw(img)
    draw.rectangle((140, 120, 1780, 860), fill=(36, 48, 86), outline=(140, 180, 230), width=4)
    draw.rectangle((380, 160, 1540, 460), fill=(72, 22, 34), outline=(235, 210, 215), width=4)
    font_lg = ImageFont.load_default(size=96)
    font_sm = ImageFont.load_default(size=44)
    draw.text((735, 200), "DEFEAT", fill=(255, 240, 240), font=font_lg)
    draw.text((715, 335), "Operation Failed", fill=(235, 200, 200), font=font_sm)
    draw.rectangle((220, 520, 1700, 800), fill=(215, 225, 240), outline=(90, 140, 200), width=3)
    draw.rectangle((1600, 880, 1820, 960), fill=(210, 65, 130))
    draw.text((1660, 898), "Retire", fill=(255, 255, 255), font=font_sm)
    defeat_bgr = pil_to_bgr(img)

    obs = classify_screen(defeat_bgr, ocr_engine)
    assert isinstance(obs, ScreenObservation)
    assert obs.state == ScreenState.DEFEAT

    # High-contrast abstract stripes with no UI text -> UNKNOWN.
    rng = np.random.default_rng(42)
    abstract = rng.integers(0, 256, size=(1013, 1920, 3), dtype=np.uint8)
    abstract[:, ::2] = (30, 80, 140)
    unk = classify_screen(abstract, ocr_engine)
    assert unk.state == ScreenState.UNKNOWN

    # Pure white flash -> TRANSITION.
    white = np.full((1013, 1920, 3), 250, dtype=np.uint8)
    assert classify_screen(white, ocr_engine).state == ScreenState.TRANSITION


def test_ocr_engine_custom_injection_and_enum_coverage():
    expected_states = {
        "TITLE_SCREEN",
        "PROMO_POPUP",
        "OUTSIDE_MAZE",
        "SIM_HUB",
        "SIM_STAGE",
        "LOBBY",
        "QUEST_PREP",
        "COMBAT",
        "VICTORY",
        "DEFEAT",
        "SELECT_RELIC",
        "SELECT_ROUTE",
        "EVENT",
        "REST",
        "SHOP",
        "SUPPORT_TYPE",
        "SUPPORT_LIST",
        "SELECT_HELPER",
        "SEARCH_RESULTS",
        "TUNE_UP",
        "TRANSITION",
        "UNKNOWN",
    }
    assert {s.value for s in ScreenState} == expected_states

    class FakeResult:
        txts = ("  Route  ", "")
        scores = (0.98, 0.1)
        boxes = np.array([[[20.0, 10.0], [100.0, 10.0], [100.0, 30.0], [20.0, 30.0]]])

    fake_ocr = OcrEngine(engine=lambda img: FakeResult())
    tiny = np.zeros((20, 80, 3), dtype=np.uint8)
    lines = fake_ocr.read_lines(tiny, enhance=False)
    assert len(lines) == 1
    assert lines[0].text == "Route"
    assert lines[0].score == pytest.approx(0.98)
    # 2x upscale of <40px crop is mapped back into [0, 80] x [0, 20].
    assert lines[0].box == Box(10, 5, 50, 15)


def test_real_capture_screen_states(ocr_engine: OcrEngine):
    # Note on explore_captures/run_20261127_083507 actual frame contents:
    # - frame_0189 is SELECT_ROUTE (3/5); actual REST screens are frame_0191 and frame_0194.
    # - frame_0280 is SELECT_RELIC (4/10); actual support sequence is 0281 (SUPPORT_TYPE),
    #   0282 (SUPPORT_LIST), 0283 (polka-dot transition veil), 0284 (SELECT_HELPER).
    cases: list[tuple[str, ScreenState, int | None, str | None, int | None]] = [
        ("frame_0001", ScreenState.OUTSIDE_MAZE, None, None, None),
        ("frame_0003", ScreenState.OUTSIDE_MAZE, None, None, None),
        ("frame_0007", ScreenState.LOBBY, 20, None, None),
        ("frame_0435", ScreenState.LOBBY, 25, None, None),
        ("frame_0009", ScreenState.QUEST_PREP, None, None, None),
        ("frame_0093", ScreenState.COMBAT, None, None, None),
        ("frame_0032", ScreenState.VICTORY, None, None, None),
        ("frame_0034", ScreenState.SELECT_RELIC, None, "0/5", 44),
        ("frame_0280", ScreenState.SELECT_RELIC, None, "4/10", 209),
        ("frame_0063", ScreenState.SELECT_ROUTE, None, "2/5", 88),
        ("frame_0102", ScreenState.SELECT_ROUTE, None, "4/5", 198),
        ("frame_0141", ScreenState.SELECT_ROUTE, None, "1/5", 44),
        ("frame_0189", ScreenState.SELECT_ROUTE, None, "3/5", 148),
        ("frame_0316", ScreenState.SELECT_ROUTE, None, "6/10", 218),
        ("frame_0240", ScreenState.EVENT, None, None, None),
        ("frame_0243", ScreenState.EVENT, None, None, None),
        ("frame_0191", ScreenState.REST, None, None, None),
        ("frame_0194", ScreenState.REST, None, None, None),
        ("frame_0292", ScreenState.SHOP, None, None, 209),
        ("frame_0281", ScreenState.SUPPORT_TYPE, None, None, 209),
        ("frame_0282", ScreenState.SUPPORT_LIST, None, None, 209),
        ("frame_0283", ScreenState.TRANSITION, None, None, None),
        ("frame_0284", ScreenState.SELECT_HELPER, None, None, None),
        ("frame_0116", ScreenState.SEARCH_RESULTS, 23, "5/5", 296),
        ("frame_0118", ScreenState.TUNE_UP, None, None, 296),
        ("frame_0217", ScreenState.TUNE_UP, None, None, 246),
        ("frame_0425", ScreenState.TUNE_UP, None, None, 344),
        ("frame_0426", ScreenState.TUNE_UP, None, None, 0),
        ("frame_0430", ScreenState.PROMO_POPUP, None, None, None),
        ("frame_0431", ScreenState.PROMO_POPUP, None, None, None),
        ("frame_0167", ScreenState.TRANSITION, None, None, None),
        ("frame_0387", ScreenState.TRANSITION, None, None, None),
    ]

    for prefix, expected_state, exp_area, exp_progress, exp_ore in cases:
        bgr = _load_frame(prefix)
        obs = classify_screen(bgr, ocr_engine)
        assert obs.state == expected_state, f"{prefix}: expected {expected_state}, got {obs}"
        if exp_area is not None:
            assert obs.area == exp_area, f"{prefix}: expected area={exp_area}, got {obs.area}"
        if exp_progress is not None:
            assert obs.progress == exp_progress, (
                f"{prefix}: expected progress={exp_progress}, got {obs.progress}"
            )
        if exp_ore is not None:
            assert obs.ore == exp_ore, f"{prefix}: expected ore={exp_ore}, got {obs.ore}"


def test_scaled_resolution_and_ocr_call_budget(ocr_engine: OcrEngine):
    class CountingOcr:
        def __init__(self, inner: OcrEngine) -> None:
            self._inner = inner
            self.calls = 0

        def read_lines(self, bgr_crop: np.ndarray, enhance: bool = True) -> list[OcrLine]:
            self.calls += 1
            return self._inner.read_lines(bgr_crop, enhance=enhance)

        def read_text(self, bgr_crop: np.ndarray, enhance: bool = True) -> str:
            self.calls += 1
            return self._inner.read_text(bgr_crop, enhance=enhance)

        def read_int(self, bgr_crop: np.ndarray) -> int | None:
            self.calls += 1
            return self._inner.read_int(bgr_crop)

    f0063 = _load_frame("frame_0063")
    scaled = cv2.resize(f0063, (1280, 675), interpolation=cv2.INTER_AREA)
    counter = CountingOcr(ocr_engine)
    obs = classify_screen(scaled, counter)  # type: ignore[arg-type]
    assert obs.state == ScreenState.SELECT_ROUTE
    assert obs.progress == "2/5"
    assert obs.ore == 88
    assert counter.calls <= 5
